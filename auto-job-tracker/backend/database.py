import sqlite3
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


class Database:
    def __init__(self, db_path: str = "job_tracker.db"):
        self.db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    external_id TEXT UNIQUE NOT NULL,
                    title TEXT NOT NULL,
                    company TEXT NOT NULL,
                    location TEXT,
                    source TEXT NOT NULL,
                    apply_url TEXT NOT NULL,
                    description TEXT,
                    salary TEXT,
                    match_score INTEGER DEFAULT 0,
                    matched_skills TEXT DEFAULT '[]',
                    trust_score INTEGER DEFAULT 0,
                    trust_status TEXT DEFAULT 'CAUTION',
                    trust_reasons TEXT DEFAULT '[]',
                    status TEXT DEFAULT 'DISCOVERED',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS status_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id INTEGER,
                    source TEXT NOT NULL,
                    company TEXT,
                    title TEXT,
                    status TEXT NOT NULL,
                    subject TEXT,
                    snippet TEXT,
                    received_at TEXT NOT NULL,
                    FOREIGN KEY (job_id) REFERENCES jobs(id)
                );

                CREATE TABLE IF NOT EXISTS apply_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id INTEGER NOT NULL,
                    attempted_at TEXT NOT NULL,
                    result TEXT NOT NULL,
                    details TEXT,
                    FOREIGN KEY (job_id) REFERENCES jobs(id)
                );
                """
            )

    def upsert_job(self, job: Dict[str, Any]) -> Optional[int]:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM jobs WHERE external_id = ?", (job["external_id"],)
            ).fetchone()
            if existing:
                return None

            cur = conn.execute(
                """
                INSERT INTO jobs (
                    external_id, title, company, location, source, apply_url,
                    description, salary, match_score, matched_skills,
                    trust_score, trust_status, trust_reasons, status,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job["external_id"],
                    job["title"],
                    job["company"],
                    job.get("location", "India"),
                    job["source"],
                    job["apply_url"],
                    job.get("description", ""),
                    job.get("salary", "Not disclosed"),
                    job.get("match_score", 0),
                    json.dumps(job.get("matched_skills", [])),
                    job.get("trust_score", 0),
                    job.get("trust_status", "CAUTION"),
                    json.dumps(job.get("trust_reasons", [])),
                    job.get("status", "DISCOVERED"),
                    now,
                    now,
                ),
            )
            return cur.lastrowid

    def list_jobs(
        self,
        status: Optional[str] = None,
        trust_status: Optional[str] = None,
        source: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        query = "SELECT * FROM jobs WHERE 1=1"
        params: List[Any] = []
        if status:
            query += " AND status = ?"
            params.append(status)
        if trust_status:
            query += " AND trust_status = ?"
            params.append(trust_status)
        if source:
            query += " AND source = ?"
            params.append(source)
        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            results = []
            for r in rows:
                item = dict(r)
                item["matched_skills"] = json.loads(item["matched_skills"] or "[]")
                item["trust_reasons"] = json.loads(item["trust_reasons"] or "[]")
                results.append(item)
            return results

    def get_job(self, job_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if not row:
                return None
            item = dict(row)
            item["matched_skills"] = json.loads(item["matched_skills"] or "[]")
            item["trust_reasons"] = json.loads(item["trust_reasons"] or "[]")
            return item

    def update_job_status(self, job_id: int, new_status: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "UPDATE jobs SET status = ?, updated_at = ? WHERE id = ?",
                (new_status, now, job_id),
            )

    def count_applied_today(self) -> int:
        today_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM apply_logs WHERE attempted_at LIKE ? AND result = 'SUBMITTED'",
                (f"{today_prefix}%",),
            ).fetchone()
            return int(row["cnt"]) if row else 0

    def log_apply_attempt(self, job_id: int, result: str, details: str = "") -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO apply_logs (job_id, attempted_at, result, details) VALUES (?, ?, ?, ?)",
                (job_id, now, result, details),
            )

    def add_status_event(self, event: Dict[str, Any]) -> None:
        with self._connect() as conn:
            # Try to link to an existing job by company name
            job_id = event.get("job_id")
            if not job_id and event.get("company"):
                row = conn.execute(
                    "SELECT id FROM jobs WHERE LOWER(company) LIKE ? ORDER BY updated_at DESC LIMIT 1",
                    (f"%{event['company'].lower()}%",),
                ).fetchone()
                if row:
                    job_id = row["id"]
                    self.update_job_status(job_id, event["status"])

            conn.execute(
                """
                INSERT INTO status_events (job_id, source, company, title, status, subject, snippet, received_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    event.get("source", "Email"),
                    event.get("company", "Unknown"),
                    event.get("title", ""),
                    event["status"],
                    event.get("subject", ""),
                    event.get("snippet", ""),
                    event.get("received_at", datetime.now(timezone.utc).isoformat()),
                ),
            )

    def list_status_events(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM status_events ORDER BY received_at DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def get_summary_stats(self) -> Dict[str, Any]:
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
            by_status = {
                r["status"]: r["cnt"]
                for r in conn.execute(
                    "SELECT status, COUNT(*) AS cnt FROM jobs GROUP BY status"
                ).fetchall()
            }
            by_trust = {
                r["trust_status"]: r["cnt"]
                for r in conn.execute(
                    "SELECT trust_status, COUNT(*) AS cnt FROM jobs GROUP BY trust_status"
                ).fetchall()
            }
            by_source = {
                r["source"]: r["cnt"]
                for r in conn.execute(
                    "SELECT source, COUNT(*) AS cnt FROM jobs GROUP BY source"
                ).fetchall()
            }
            return {
                "total_jobs": total,
                "applied_today": self.count_applied_today(),
                "by_status": by_status,
                "by_trust": by_trust,
                "by_source": by_source,
            }
