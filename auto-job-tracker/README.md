# AutoJob Pulse — Automated Job Application & Tracking System

Pre-configured for **Dinakarasu S** (Core Java, J2EE, Servlets, JSP, JDBC, MySQL, HTML/CSS).

## What's Included
- **Real-Time Job Monitor (`backend/job_monitor.py`)**: Continuously polls Remotive, Arbeitnow, and Adzuna India (Chennai/India local jobs) on an APScheduler background loop.
- **Company Trust & Scam Filter (`backend/trust_filter.py`)**: Scores every listing (0–100) as `VERIFIED`, `CAUTION`, or `BLOCKED` by checking against scam red flags (fees/deposits), HTTPS/ATS domains, corporate email domains, and known employer lists.
- **Resume Matcher (`backend/resume_matcher.py`)**: Matches live descriptions against `config/profile.json` and filters out senior/unpaid roles.
- **Playwright Auto-Applier (`backend/auto_applier.py`)**: Autofills ATS forms and attaches your resume PDF, with built-in daily rate caps and automatic CAPTCHA pause (`READY_FOR_MANUAL`) to protect your accounts.
- **Unified Status Aggregator (`backend/status_aggregator.py`)**: Connects to Gmail IMAP to parse status updates from **LinkedIn**, **Naukri**, and direct recruiter emails (`APPLIED`, `SHORTLISTED`, `INTERVIEW`, `OFFER`, `REJECTED`).
- **Mobile Push Alerts (`backend/notifier.py`)**: Sends instant push alerts to your phone via **ntfy.sh** (free Android/iOS app) and/or **Telegram**.
- **Dashboard (`frontend/`)**: Responsive dark-mode UI served directly at `http://localhost:8000`.

## Quick Start (Local)
1. Copy your resume PDF (`Dinakarasu S_2022_B.E(ECE) java.pdf`) into the `config/` folder.
2. Copy `.env.example` to `.env` and fill in:
   - `NTFY_TOPIC`: Pick any private topic name, install the **ntfy** app on your phone, and subscribe to that topic.
   - `GMAIL_EMAIL` & `GMAIL_APP_PASSWORD`: Create a Google App Password to enable automatic Email/LinkedIn/Naukri status tracking.
   - *(Optional)* `ADZUNA_APP_ID` & `ADZUNA_APP_KEY` from [developer.adzuna.com](https://developer.adzuna.com/) for Chennai/India local job feeds.
3. Install dependencies and run:
   ```bash
   pip install -r requirements.txt
   playwright install chromium
   uvicorn backend.main:app --reload
   ```
4. Open `http://localhost:8000` in your browser.

## 24/7 Cloud Deployment
Deploy directly using the included `Dockerfile` on **Render**, **Railway**, **Fly.io**, or **Google Cloud Run** (with a persistent volume or PostgreSQL database).
