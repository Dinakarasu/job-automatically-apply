import os
import re
import imaplib
import email
from email.header import decode_header
from datetime import datetime, timezone
from typing import Any, Dict, List


STATUS_PATTERNS = [
    ("OFFER", [r"offer letter", r"pleased to offer", r"congratulations.*offer"]),
    ("INTERVIEW", [r"interview", r"schedule a call", r"technical round", r"assessment link", r"coding test"]),
    ("SHORTLISTED", [r"shortlisted", r"moved to the next stage", r"profile shortlisted", r"recruiter viewed"]),
    ("REJECTED", [r"unfortunately", r"not moving forward", r"regret to inform", r"position has been filled"]),
    ("APPLIED", [r"application received", r"thank you for applying", r"applied successfully", r"your application to"]),
]


def _decode_mime(value: str) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    decoded = []
    for text, charset in parts:
        if isinstance(text, bytes):
            decoded.append(text.decode(charset or "utf-8", errors="ignore"))
        else:
            decoded.append(text)
    return "".join(decoded)


def _detect_source(sender: str, subject: str) -> str:
    combined = f"{sender} {subject}".lower()
    if "linkedin" in combined:
        return "LinkedIn"
    if "naukri" in combined:
        return "Naukri"
    return "Email"


def _classify_status(subject: str, body: str) -> str:
    text = f"{subject} {body}".lower()
    for status, patterns in STATUS_PATTERNS:
        if any(re.search(pat, text) for pat in patterns):
            return status
    return "UPDATE"


def _extract_company(sender: str, subject: str) -> str:
    # Try "at <Company>" or "from <Company>" in subject
    m = re.search(r"(?:at|from|with)\s+([A-Z][A-Za-z0-9&\s\.]{1,35})", subject)
    if m:
        return m.group(1).strip(" -|:,.")
    # Fallback to sender display name
    name_part = sender.split("<")[0].strip().strip('"')
    return name_part or "Unknown"


class StatusAggregator:
    """
    Connects to Gmail via IMAP (App Password) and aggregates status updates
    from LinkedIn, Naukri, and direct recruiter emails into unified timeline events.
    """

    def __init__(self) -> None:
        self.gmail_user = os.getenv("GMAIL_EMAIL", "").strip()
        self.gmail_pass = os.getenv("GMAIL_APP_PASSWORD", "").strip()

    def fetch_recent_updates(self, max_emails: int = 25) -> List[Dict[str, Any]]:
        if not self.gmail_user or not self.gmail_pass:
            return []

        events: List[Dict[str, Any]] = []
        mail = None
        try:
            mail = imaplib.IMAP4_SSL("imap.gmail.com")
            mail.login(self.gmail_user, self.gmail_pass)
            mail.select("INBOX")

            # Search for job-related emails from LinkedIn, Naukri, or recruiters
            status, messages = mail.search(
                None,
                '(OR (OR (FROM "linkedin") (FROM "naukri")) (OR (SUBJECT "application") (SUBJECT "interview")))',
            )
            if status != "OK" or not messages[0]:
                return []

            msg_ids = messages[0].split()[-max_emails:]
            for msg_id in reversed(msg_ids):
                _, msg_data = mail.fetch(msg_id, "(RFC822)")
                if not msg_data or not msg_data[0]:
                    continue
                raw_email = msg_data[0][1]
                msg = email.message_from_bytes(raw_email)

                subject = _decode_mime(msg.get("Subject", ""))
                sender = _decode_mime(msg.get("From", ""))
                body = ""
                if msg.is_multipart():
                    for part in msg.walk():
                        if part.get_content_type() == "text/plain":
                            payload = part.get_payload(decode=True)
                            if payload:
                                body = payload.decode(errors="ignore")
                                break
                else:
                    payload = msg.get_payload(decode=True)
                    if payload:
                        body = payload.decode(errors="ignore")

                detected_status = _classify_status(subject, body[:1200])
                if detected_status == "UPDATE":
                    continue

                events.append(
                    {
                        "source": _detect_source(sender, subject),
                        "company": _extract_company(sender, subject),
                        "title": subject[:80],
                        "status": detected_status,
                        "subject": subject[:160],
                        "snippet": re.sub(r"\s+", " ", body).strip()[:220],
                        "received_at": datetime.now(timezone.utc).isoformat(),
                    }
                )
        except Exception as exc:
            print(f"[StatusAggregator] IMAP sync error: {exc}")
        finally:
            if mail is not None:
                try:
                    mail.logout()
                except Exception:
                    pass

        return events
