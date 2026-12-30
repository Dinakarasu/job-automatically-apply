import json
import re
import hashlib
import urllib.request
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROFILE_PATH = ROOT / "config" / "profile.json"
DATA_PATH = ROOT / "data" / "jobs.json"

SCAM_RED_FLAGS = [
    "registration fee", "security deposit", "pay to apply", "training fee",
    "refundable deposit", "whatsapp only", "telegram only",
    "part time typing job", "data entry without interview", "send money"
]

TRUSTED_COMPANIES = {
    "tcs", "tata consultancy services", "infosys", "wipro", "hcl", "hcltech",
    "cognizant", "accenture", "capgemini", "tech mahindra", "zoho", "freshworks",
    "amazon", "google", "microsoft", "ibm", "oracle", "sap", "deloitte",
    "paypal", "walmart", "cisco", "adobe", "atlassian", "razorpay", "flipkart"
}

TRUSTED_DOMAINS = (
    "greenhouse.io", "lever.co", "myworkdayjobs.com", "icims.com",
    "smartrecruiters.com", "ashbyhq.com", "naukri.com", "linkedin.com",
    "remotive.com", "arbeitnow.com"
)


def fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "AutoJobPulse-GHActions/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8", errors="ignore"))


def evaluate_trust(company: str, title: str, description: str, url: str):
    score = 65
    reasons = []
    text = f"{title} {description}".lower()
    comp = (company or "").strip().lower()

    for flag in SCAM_RED_FLAGS:
        if flag in text:
            score -= 45
            reasons.append(f"Scam flag: {flag}")

    if any(k in comp for k in TRUSTED_COMPANIES):
        score += 30
        reasons.append("Recognized employer")

    if not comp or comp in ("confidential", "undisclosed", "n/a"):
        score -= 25
        reasons.append("Undisclosed company")

    parsed = urllib.parse.urlparse(url or "")
    if parsed.scheme == "https":
        score += 5
    else:
        score -= 15
        reasons.append("Non-HTTPS link")

    if any(d in parsed.netloc.lower() for d in TRUSTED_DOMAINS):
        score += 10
        reasons.append("Trusted job board/ATS")

    if len(description or "") >= 120:
        score += 5
    else:
        score -= 10
        reasons.append("Short description")

    score = max(0, min(100, score))
    status = "VERIFIED" if score >= 75 else ("CAUTION" if score >= 45 else "BLOCKED")
    return score, status, reasons


def score_match(title: str, description: str, location: str, profile: dict):
    text = f"{title} {description}".lower()
    title_l = (title or "").lower()
    loc_l = (location or "").lower()

    for kw in profile.get("exclude_keywords", []):
        if kw.lower() in title_l:
            return 0, [], True

    matched = []
    seen = set()
    for skill in profile.get("skills", []):
        if skill.lower() in text and skill.lower() not in seen:
            seen.add(skill.lower())
            matched.append(skill)

    skill_score = min(60, len(matched) * 12)
    role_score = 30 if "java" in title_l else (20 if any(w in title_l for w in ("software", "backend", "developer", "engineer")) else 0)
    loc_score = 10 if any(pl.lower() in loc_l for pl in profile.get("preferred_locations", [])) else 0
    return min(100, skill_score + role_score + loc_score), matched, False


def make_id(source: str, url: str, title: str) -> str:
    return hashlib.sha256(f"{source}:{url}:{title}".encode("utf-8")).hexdigest()[:16]


def main():
    profile = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    raw_jobs = []

    # 1. Remotive Public API
    try:
        rem = fetch_json("https://remotive.com/api/remote-jobs?search=java&limit=25")
        for item in rem.get("jobs", []):
            raw_jobs.append({
                "title": item.get("title", ""),
                "company": item.get("company_name", "Unknown"),
                "location": item.get("candidate_required_location", "Remote"),
                "source": "Remotive",
                "apply_url": item.get("url", ""),
                "description": re.sub(r"<[^>]+>", " ", item.get("description", ""))[:1800],
                "salary": item.get("salary") or "Not disclosed",
            })
    except Exception as e:
        print(f"Remotive fetch skipped: {e}")

    # 2. Arbeitnow Public API
    try:
        arb = fetch_json("https://www.arbeitnow.com/api/job-board-api")
        for item in arb.get("data", [])[:40]:
            title = item.get("title", "")
            desc = re.sub(r"<[^>]+>", " ", item.get("description", ""))
            if not any(k in f"{title} {desc}".lower() for k in ("java", "software", "backend", "developer")):
                continue
            raw_jobs.append({
                "title": title,
                "company": item.get("company_name", "Unknown"),
                "location": item.get("location", "Remote"),
                "source": "Arbeitnow",
                "apply_url": item.get("url", ""),
                "description": desc[:1800],
                "salary": "Not disclosed",
            })
    except Exception as e:
        print(f"Arbeitnow fetch skipped: {e}")

    processed = []
    seen_ids = set()
    for r in raw_jobs:
        jid = make_id(r["source"], r["apply_url"], r["title"])
        if jid in seen_ids:
            continue
        seen_ids.add(jid)

        match_score, matched_skills, excluded = score_match(r["title"], r["description"], r["location"], profile)
        if excluded:
            continue
        trust_score, trust_status, trust_reasons = evaluate_trust(r["company"], r["title"], r["description"], r["apply_url"])

        processed.append({
            "id": jid,
            "title": r["title"],
            "company": r["company"],
            "location": r["location"],
            "source": r["source"],
            "apply_url": r["apply_url"],
            "salary": r["salary"],
            "match_score": match_score,
            "matched_skills": matched_skills,
            "trust_score": trust_score,
            "trust_status": trust_status,
            "trust_reasons": trust_reasons,
        })

    processed.sort(key=lambda x: (x["trust_score"], x["match_score"]), reverse=True)
    output = {
        "last_updated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "jobs": processed[:80],
    }
    DATA_PATH.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(f"Saved {len(output['jobs'])} jobs to {DATA_PATH}")


if __name__ == "__main__":
    main()
