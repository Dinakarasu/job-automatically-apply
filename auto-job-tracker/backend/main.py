import os
import json
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from backend.database import Database
from backend.job_monitor import JobMonitor
from backend.trust_filter import evaluate_company_trust
from backend.resume_matcher import score_job_against_profile
from backend.status_aggregator import StatusAggregator
from backend.auto_applier import AutoApplier
from backend.notifier import PushNotifier

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
PROFILE_PATH = BASE_DIR / "config" / "profile.json"
FRONTEND_DIR = BASE_DIR / "frontend"

with open(PROFILE_PATH, "r", encoding="utf-8") as f:
    PROFILE = json.load(f)

db = Database(os.getenv("DB_PATH", "job_tracker.db"))
monitor = JobMonitor()
aggregator = StatusAggregator()
applier = AutoApplier(PROFILE)
notifier = PushNotifier()
scheduler = AsyncIOScheduler()

app = FastAPI(title="Auto Job Application & Tracking System", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class StatusUpdateRequest(BaseModel):
    status: str


class ManualEventRequest(BaseModel):
    source: str
    company: str
    title: str
    status: str
    snippet: str = ""


async def run_job_scan_cycle() -> dict:
    raw_jobs = await monitor.fetch_all(query="java")
    added = 0
    auto_applied = 0
    prefs = PROFILE.get("preferences", {})
    min_match = prefs.get("min_match_score", 60)
    min_trust = prefs.get("min_trust_score", 70)
    daily_limit = prefs.get("daily_apply_limit", 20)

    for raw in raw_jobs:
        match_score, matched_skills, excluded = score_job_against_profile(
            raw["title"], raw.get("description", ""), raw.get("location", ""), PROFILE
        )
        if excluded:
            continue

        trust_score, trust_status, trust_reasons = evaluate_company_trust(
            raw["company"], raw["title"], raw.get("description", ""), raw["apply_url"]
        )

        initial_status = "BLOCKED" if trust_status == "BLOCKED" else "DISCOVERED"
        raw.update(
            {
                "match_score": match_score,
                "matched_skills": matched_skills,
                "trust_score": trust_score,
                "trust_status": trust_status,
                "trust_reasons": trust_reasons,
                "status": initial_status,
            }
        )

        job_id = db.upsert_job(raw)
        if job_id is None:
            continue
        added += 1

        # High-value match notification & optional auto-apply
        if match_score >= min_match and trust_score >= min_trust:
            if prefs.get("auto_apply_enabled") and db.count_applied_today() < daily_limit:
                result_status, details = await applier.apply_to_job(raw)
                db.update_job_status(job_id, result_status)
                db.log_apply_attempt(job_id, "SUBMITTED" if result_status == "APPLIED" else result_status, details)
                if result_status == "APPLIED":
                    auto_applied += 1
                await notifier.send(
                    title=f"{result_status}: {raw['company']}",
                    message=f"{raw['title']} (Match {match_score}% | Trust {trust_score}%)",
                    click_url=raw["apply_url"],
                )
            else:
                await notifier.send(
                    title=f"New Verified Match: {raw['company']}",
                    message=f"{raw['title']} in {raw['location']} (Match {match_score}% | Trust {trust_score}%)",
                    click_url=raw["apply_url"],
                )

    return {"scanned": len(raw_jobs), "added": added, "auto_applied": auto_applied}


async def run_email_sync_cycle() -> dict:
    events = aggregator.fetch_recent_updates()
    for ev in events:
        db.add_status_event(ev)
        if ev["status"] in ("INTERVIEW", "SHORTLISTED", "OFFER"):
            await notifier.send(
                title=f"{ev['status']} Alert ({ev['source']})",
                message=f"{ev['company']}: {ev['subject']}",
                priority="high",
            )
    return {"synced_events": len(events)}


@app.on_event("startup")
async def on_startup() -> None:
    poll_sec = int(os.getenv("POLL_INTERVAL_SECONDS", "300"))
    email_sec = int(os.getenv("EMAIL_SYNC_INTERVAL_SECONDS", "180"))
    scheduler.add_job(run_job_scan_cycle, "interval", seconds=poll_sec, id="job_scan")
    scheduler.add_job(run_email_sync_cycle, "interval", seconds=email_sec, id="email_sync")
    scheduler.start()


@app.on_event("shutdown")
async def on_shutdown() -> None:
    scheduler.shutdown(wait=False)


@app.get("/api/profile")
def get_profile():
    return PROFILE


@app.get("/api/stats")
def get_stats():
    return db.get_summary_stats()


@app.get("/api/jobs")
def get_jobs(
    status: Optional[str] = None,
    trust_status: Optional[str] = None,
    source: Optional[str] = None,
):
    return db.list_jobs(status=status, trust_status=trust_status, source=source)


@app.post("/api/scan")
async def trigger_scan():
    return await run_job_scan_cycle()


@app.post("/api/sync-status")
async def trigger_email_sync():
    return await run_email_sync_cycle()


@app.post("/api/jobs/{job_id}/apply")
async def apply_single_job(job_id: int):
    job = db.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job["trust_status"] == "BLOCKED":
        raise HTTPException(status_code=400, detail="Blocked by company trust filter")

    result_status, details = await applier.apply_to_job(job)
    db.update_job_status(job_id, result_status)
    db.log_apply_attempt(job_id, "SUBMITTED" if result_status == "APPLIED" else result_status, details)
    await notifier.send(
        title=f"Application {result_status}",
        message=f"{job['title']} at {job['company']} — {details}",
        click_url=job["apply_url"],
    )
    return {"job_id": job_id, "status": result_status, "details": details}


@app.patch("/api/jobs/{job_id}/status")
def patch_job_status(job_id: int, req: StatusUpdateRequest):
    job = db.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    db.update_job_status(job_id, req.status.upper())
    return {"job_id": job_id, "status": req.status.upper()}


@app.get("/api/events")
def get_events():
    return db.list_status_events()


@app.post("/api/events")
async def create_manual_event(req: ManualEventRequest):
    event = req.model_dump()
    db.add_status_event(event)
    if event["status"].upper() in ("INTERVIEW", "SHORTLISTED", "OFFER"):
        await notifier.send(
            title=f"{event['status'].upper()} ({event['source']})",
            message=f"{event['company']} — {event['title']}",
            priority="high",
        )
    return {"ok": True}


@app.post("/api/test-push")
async def test_push():
    res = await notifier.send(
        title="Job Tracker Connected",
        message="Mobile push alerts are active for Dinakarasu S.",
        priority="default",
    )
    return res


# Serve Frontend Dashboard
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    @app.get("/")
    def serve_dashboard():
        return FileResponse(str(FRONTEND_DIR / "index.html"))
