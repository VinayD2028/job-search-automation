"""
modules/scheduler.py — Manages Apify cloud schedules for daily midnight scraping.
Schedules run entirely on Apify's servers — your PC does not need to be on.
"""

import logging
import requests
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import (APIFY_API_TOKEN, APIFY_ACTORS, JOB_BOARDS,
                    APIFY_SCHEDULE_CRON, JOB_TITLES, MAX_JOBS_PER_BOARD)

logger = logging.getLogger(__name__)
BASE_URL = "https://api.apify.com/v2"


def _headers():
    return {"Authorization": f"Bearer {APIFY_API_TOKEN}"}


# ── Schedule Management ────────────────────────────────────────────────────

def list_schedules() -> list:
    """Return all existing Apify schedules for this account."""
    r = requests.get(f"{BASE_URL}/schedules", headers=_headers(), timeout=15)
    r.raise_for_status()
    return r.json().get("data", {}).get("items", [])


def delete_schedule(schedule_id: str):
    r = requests.delete(f"{BASE_URL}/schedules/{schedule_id}",
                        headers=_headers(), timeout=15)
    r.raise_for_status()


def create_schedule(board: str, actor_id: str, run_input: dict) -> dict:
    """Create a daily midnight Apify schedule for one board."""
    payload = {
        "name"       : f"job-search-{board}-daily",
        "cronExpression": APIFY_SCHEDULE_CRON,
        "isEnabled"  : True,
        "isExclusive": False,
        "timezone"   : "America/New_York",
        "actions"    : [{
            "type"   : "RUN_ACTOR",
            "actorId": actor_id,
            "input"  : run_input,
            "options": {
                "build"        : "latest",
                "timeoutSecs"  : 3600,
                "memoryMbytes" : 1024,
            }
        }]
    }
    r = requests.post(f"{BASE_URL}/schedules",
                      headers=_headers(), json=payload, timeout=15)
    r.raise_for_status()
    return r.json().get("data", {})


def _build_run_inputs() -> dict:
    """Build actor run inputs for each board."""
    titles_str = " OR ".join(f'"{t}"' for t in JOB_TITLES[:6])

    return {
        "linkedin": {
            "title"          : " ".join(JOB_TITLES[:6]),
            "location"       : "United States",
            "rows"           : MAX_JOBS_PER_BOARD,
            "experienceLevel": "Entry level",
            "publishedAt"    : "Past week",
            "proxy"          : {"useApifyProxy": True},
        },
        "indeed": {
            "position"  : " OR ".join(JOB_TITLES[:5]),
            "country"   : "US",
            "location"  : "United States",
            "maxItems"  : MAX_JOBS_PER_BOARD,
            "parseItems": True,
            "proxy"     : {"useApifyProxy": True},
        },
        "glassdoor": {
            "keyword"  : " OR ".join(JOB_TITLES[:5]),
            "location" : "United States",
            "maxItems" : MAX_JOBS_PER_BOARD,
            "proxy"    : {"useApifyProxy": True},
        },
    }


def setup_all_schedules(status_cb=None) -> dict:
    """
    Create daily midnight schedules for all enabled boards on Apify.
    Deletes any existing job-search schedules first to avoid duplicates.
    Returns {board: schedule_id}.
    """
    results = {}

    # Remove old job-search schedules
    if status_cb:
        status_cb("🗑️ Removing old schedules...")
    existing = list_schedules()
    for s in existing:
        if "job-search" in s.get("name", ""):
            delete_schedule(s["id"])
            if status_cb:
                status_cb(f"   Deleted: {s['name']}")

    run_inputs = _build_run_inputs()

    for board, actor_id in APIFY_ACTORS.items():
        if not JOB_BOARDS.get(board):
            continue
        if status_cb:
            status_cb(f"⏰ Creating schedule for {board.capitalize()}...")
        try:
            sched = create_schedule(board, actor_id, run_inputs[board])
            results[board] = sched.get("id", "?")
            if status_cb:
                status_cb(f"   ✅ {board.capitalize()} scheduled — ID: {sched.get('id')}")
        except Exception as e:
            logger.error(f"Failed to schedule {board}: {e}")
            if status_cb:
                status_cb(f"   ❌ {board.capitalize()} failed: {e}")

    return results


def get_schedule_status() -> list:
    """
    Return current status of all job-search schedules.
    Each item: {board, schedule_id, next_run, is_enabled}
    """
    schedules = list_schedules()
    result    = []
    for s in schedules:
        if "job-search" in s.get("name", ""):
            board = s["name"].replace("job-search-", "").replace("-daily", "")
            result.append({
                "board"      : board,
                "schedule_id": s.get("id"),
                "next_run"   : s.get("nextRunAt", "Unknown"),
                "is_enabled" : s.get("isEnabled", False),
                "cron"       : s.get("cronExpression", ""),
            })
    return result


def trigger_manual_run(board: str, status_cb=None) -> dict:
    """Trigger an immediate Apify actor run (not scheduled — on demand)."""
    from modules.scraper import scrape_jobs
    if status_cb:
        status_cb(f"🚀 Triggering manual {board} run...")
    return scrape_jobs(status_cb=status_cb, boards={board: True})


def get_last_runs() -> list:
    """Get the last 10 actor runs across all job-search actors."""
    runs = []
    for board, actor_id in APIFY_ACTORS.items():
        if not JOB_BOARDS.get(board):
            continue
        try:
            actor_name = actor_id.split("/")[1]
            r = requests.get(
                f"{BASE_URL}/acts/{actor_id}/runs",
                headers=_headers(),
                params={"limit": 3, "desc": True},
                timeout=15
            )
            if r.ok:
                for run in r.json().get("data", {}).get("items", []):
                    runs.append({
                        "board"     : board,
                        "run_id"    : run.get("id"),
                        "status"    : run.get("status"),
                        "started_at": run.get("startedAt", "")[:16],
                        "finished_at": run.get("finishedAt", "")[:16],
                        "items"     : run.get("stats", {}).get("outputItemCount", 0),
                    })
        except Exception as e:
            logger.warning(f"Could not fetch runs for {board}: {e}")
    runs.sort(key=lambda x: x["started_at"], reverse=True)
    return runs[:10]
