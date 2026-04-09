"""
modules/gmail_tracker.py — Gmail API integration for application tracking
"""

import base64
import logging
import os
import re
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import (GMAIL_CREDENTIALS_FILE, GMAIL_TOKEN_FILE,
                    GMAIL_SCOPES, GMAIL_LABELS, YOUR_EMAIL, YOUR_NAME)
from modules.database import get_jobs, update_job_status, get_application

logger = logging.getLogger(__name__)


def get_gmail_service():
    """Authenticate and return Gmail API service."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    creds = None

    if GMAIL_TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(GMAIL_TOKEN_FILE), GMAIL_SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not GMAIL_CREDENTIALS_FILE.exists():
                raise FileNotFoundError(
                    f"Gmail credentials not found at {GMAIL_CREDENTIALS_FILE}\n"
                    "Please download credentials.json from Google Cloud Console\n"
                    "and save it as credentials/gmail_credentials.json"
                )
            flow = InstalledAppFlow.from_client_secrets_file(
                str(GMAIL_CREDENTIALS_FILE), GMAIL_SCOPES
            )
            creds = flow.run_local_server(port=0)

        GMAIL_TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
        GMAIL_TOKEN_FILE.write_text(creds.to_json())

    return build("gmail", "v1", credentials=creds)


def ensure_labels(service) -> dict:
    """Create job tracking labels in Gmail if they don't exist."""
    existing = service.users().labels().list(userId="me").execute().get("labels", [])
    existing_map = {l["name"]: l["id"] for l in existing}

    label_ids = {}
    for key, label_name in GMAIL_LABELS.items():
        if label_name in existing_map:
            label_ids[key] = existing_map[label_name]
        else:
            # Create nested label (Jobs/Applied etc.)
            parts = label_name.split("/")
            if len(parts) > 1:
                parent = parts[0]
                if parent not in existing_map:
                    body = {"name": parent, "labelListVisibility": "labelShow",
                            "messageListVisibility": "show"}
                    result = service.users().labels().create(userId="me", body=body).execute()
                    existing_map[parent] = result["id"]

            body = {"name": label_name, "labelListVisibility": "labelShow",
                    "messageListVisibility": "show"}
            result = service.users().labels().create(userId="me", body=body).execute()
            label_ids[key] = result["id"]

    return label_ids


# ── Reply Detection ────────────────────────────────────────────────────────

INTERVIEW_KEYWORDS = [
    "interview", "schedule a call", "speak with you", "meet with",
    "next steps", "interested in your", "shortlisted", "screening",
    "phone screen", "video interview", "technical interview"
]

REJECTION_KEYWORDS = [
    "not moving forward", "not selected", "decided to move forward with other",
    "filled the position", "won't be moving", "unfortunately", "regret to inform",
    "other candidates", "position has been filled", "not a match"
]

OFFER_KEYWORDS = [
    "offer letter", "job offer", "pleased to offer", "offer of employment",
    "compensation package", "start date", "we would like to offer"
]


def classify_email(subject: str, body: str) -> str | None:
    """Returns 'interview', 'rejected', 'offer', or None."""
    text = (subject + " " + body).lower()

    if any(kw in text for kw in OFFER_KEYWORDS):
        return "offer"
    if any(kw in text for kw in INTERVIEW_KEYWORDS):
        return "interview"
    if any(kw in text for kw in REJECTION_KEYWORDS):
        return "rejected"
    return None


def get_email_body(msg_payload) -> str:
    body = ""
    if "parts" in msg_payload:
        for part in msg_payload["parts"]:
            if part["mimeType"] == "text/plain":
                data = part["body"].get("data", "")
                body += base64.urlsafe_b64decode(data + "==").decode("utf-8", errors="ignore")
    else:
        data = msg_payload.get("body", {}).get("data", "")
        if data:
            body = base64.urlsafe_b64decode(data + "==").decode("utf-8", errors="ignore")
    return body


def scan_inbox_for_updates() -> list:
    """
    Scan Gmail inbox for replies related to job applications.
    Returns list of updates: [{job_id, company, old_status, new_status, email_subject}]
    """
    updates = []

    try:
        service    = get_gmail_service()
        label_ids  = ensure_labels(service)
        applied    = get_jobs(status="applied") + get_jobs(status="interview")

        if not applied:
            return []

        # Search emails from the past 60 days
        query = "in:inbox newer_than:60d"
        result = service.users().messages().list(
            userId="me", q=query, maxResults=100
        ).execute()
        messages = result.get("messages", [])

        for msg_meta in messages:
            try:
                msg = service.users().messages().get(
                    userId="me", messageId=msg_meta["id"], format="full"
                ).execute()
                headers = {h["name"]: h["value"]
                           for h in msg["payload"].get("headers", [])}
                subject = headers.get("Subject", "")
                sender  = headers.get("From", "").lower()
                body    = get_email_body(msg["payload"])

                # Match against applied companies
                for job in applied:
                    company_lower = job["company"].lower()
                    domain = company_lower.replace(" ", "").replace(",", "")[:12]

                    if domain in sender or company_lower in sender or company_lower in body.lower():
                        new_status = classify_email(subject, body)
                        if new_status and new_status != job["status"]:
                            # Apply Gmail label
                            label_id = label_ids.get(new_status)
                            if label_id:
                                service.users().messages().modify(
                                    userId="me",
                                    id=msg_meta["id"],
                                    body={"addLabelIds": [label_id]}
                                ).execute()

                            update_job_status(job["job_id"], new_status,
                                              f"Auto-detected from email: {subject[:80]}")

                            updates.append({
                                "job_id"      : job["job_id"],
                                "company"     : job["company"],
                                "title"       : job["title"],
                                "old_status"  : job["status"],
                                "new_status"  : new_status,
                                "email_subject": subject,
                            })
                            break  # Don't double-count same email

            except Exception as e:
                logger.warning(f"Error processing email: {e}")
                continue

    except Exception as e:
        logger.error(f"Gmail scan error: {e}")
        raise

    return updates


def get_gmail_thread_summary(thread_id: str) -> list:
    """Get all messages in a thread."""
    try:
        service = get_gmail_service()
        thread  = service.users().threads().get(
            userId="me", id=thread_id, format="metadata"
        ).execute()
        msgs = []
        for msg in thread.get("messages", []):
            headers = {h["name"]: h["value"]
                       for h in msg["payload"].get("headers", [])}
            msgs.append({
                "date"   : headers.get("Date", ""),
                "from"   : headers.get("From", ""),
                "subject": headers.get("Subject", ""),
            })
        return msgs
    except Exception:
        return []


def is_gmail_connected() -> bool:
    """Check if Gmail credentials exist and are valid."""
    try:
        get_gmail_service()
        return True
    except Exception:
        return False
