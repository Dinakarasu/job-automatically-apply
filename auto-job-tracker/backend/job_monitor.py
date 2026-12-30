import os
import hashlib
import httpx
from typing import Any, Dict, List


class JobMonitor:
    """
    Polls live job boards & public APIs in real-time:
    - Arbeitnow Public Job Board API (no key required)
    - Remotive Public Tech Jobs API (no key required)
    - Adzuna India API (optional free API key for Chennai/India local jobs)
    - Pluggable hooks for RSS feeds / Naukri / LinkedIn alert digests
    """

    def __init__(self) -> None:
        self.adzuna_id = os.getenv("ADZUNA_APP_ID", "").strip()
        self.adzuna_key = os.getenv("ADZUNA_APP_KEY", "").strip()
        self.adzuna_country = os.getenv("ADZUNA_COUNTRY", "in").strip()

    @staticmethod
    def _make_id(source: str, url: str, title: str) -> str:
        raw = f"{source}:{url}:{title}".encode("utf-8")
        return hashlib.sha256(raw).hexdigest()[:24]

    async def fetch_all(self, query: str = "java") -> List[Dict[str, Any]]:
        jobs: List[Dict[str, Any]] = []
        async with httpx.AsyncClient(timeout=15.0) as client:
            jobs.extend(await self._fetch_remotive(client, query))
            jobs.extend(await self._fetch_arbeitnow(client))
            if self.adzuna_id and self.adzuna_key:
                jobs.extend(await self._fetch_adzuna(client, query))
        return jobs

    async def _fetch_remotive(self, client: httpx.AsyncClient, query: str) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        try:
            r = await client.get(
                "https://remotive.com/api/remote-jobs",
                params={"search": query, "limit": 20},
            )
            if r.is_success:
                for item in r.json().get("jobs", []):
                    url = item.get("url", "")
                    title = item.get("title", "Software Developer")
                    out.append(
                        {
                            "external_id": self._make_id("Remotive", url, title),
                            "title": title,
                            "company": item.get("company_name", "Unknown"),
                            "location": item.get("candidate_required_location", "Remote"),
                            "source": "Remotive",
                            "apply_url": url,
                            "description": item.get("description", "")[:2500],
                            "salary": item.get("salary") or "Not disclosed",
                        }
                    )
        except Exception:
            pass
        return out

    async def _fetch_arbeitnow(self, client: httpx.AsyncClient) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        try:
            r = await client.get("https://www.arbeitnow.com/api/job-board-api")
            if r.is_success:
                for item in r.json().get("data", [])[:30]:
                    title = item.get("title", "")
                    desc = item.get("description", "")
                    if not any(k in f"{title} {desc}".lower() for k in ("java", "software", "backend", "developer")):
                        continue
                    url = item.get("url", "")
                    out.append(
                        {
                            "external_id": self._make_id("Arbeitnow", url, title),
                            "title": title,
                            "company": item.get("company_name", "Unknown"),
                            "location": item.get("location", "Remote"),
                            "source": "Arbeitnow",
                            "apply_url": url,
                            "description": desc[:2500],
                            "salary": "Not disclosed",
                        }
                    )
        except Exception:
            pass
        return out

    async def _fetch_adzuna(self, client: httpx.AsyncClient, query: str) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        try:
            endpoint = f"https://api.adzuna.com/v1/api/jobs/{self.adzuna_country}/search/1"
            r = await client.get(
                endpoint,
                params={
                    "app_id": self.adzuna_id,
                    "app_key": self.adzuna_key,
                    "what": f"{query} developer",
                    "where": "Chennai",
                    "results_per_page": 20,
                },
            )
            if r.is_success:
                for item in r.json().get("results", []):
                    url = item.get("redirect_url", "")
                    title = item.get("title", "")
                    sal_min = item.get("salary_min")
                    sal_max = item.get("salary_max")
                    salary = f"₹{int(sal_min):,} - ₹{int(sal_max):,}" if sal_min and sal_max else "Not disclosed"
                    out.append(
                        {
                            "external_id": self._make_id("Adzuna", url, title),
                            "title": title,
                            "company": item.get("company", {}).get("display_name", "Unknown"),
                            "location": item.get("location", {}).get("display_name", "Chennai"),
                            "source": "Adzuna India",
                            "apply_url": url,
                            "description": item.get("description", "")[:2500],
                            "salary": salary,
                        }
                    )
        except Exception:
            pass
        return out
