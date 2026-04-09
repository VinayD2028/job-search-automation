"""
modules/scraper.py — Apify-based job scraper using 100% free actors.

Free actors used:
  LinkedIn : worldunboxer/rapid-linkedin-scraper  (free, platform usage only)
  Indeed   : george.the.developer/indeed-job-scraper (free, platform usage only)

No login, no browser, no paid actor rental needed.
"""

import hashlib
import logging
from datetime import datetime
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from config import (
    APIFY_API_TOKEN, JOB_BOARDS, JOB_TITLES,
    EXPERIENCE_LEVELS_WANTED, SENIORITY_EXCLUDE_KEYWORDS,
    KEYWORDS_REQUIRED, MIN_MATCH_SCORE, MAX_JOBS_PER_BOARD,
)
from modules.database import insert_job, job_exists

logger = logging.getLogger(__name__)

# ── LinkedIn experience level codes ───────────────────────────────────────
# 1=Internship 2=Entry level 3=Associate 4=Mid-Senior 5=Director 6=Executive
LINKEDIN_EXP_ENTRY = "2"

# ── LinkedIn job posting time codes ───────────────────────────────────────
# r86400=24h  r604800=1 week  r2592000=1 month
LINKEDIN_TIME = "r2592000"   # past week — fresh jobs daily


def get_apify_client():
    try:
        from apify_client import ApifyClient
    except ImportError:
        raise ImportError("apify-client not installed. Run: pip install apify-client")
    if not APIFY_API_TOKEN:
        raise ValueError(
            "APIFY_API_TOKEN is empty.\n"
            "1. Sign up free at https://apify.com\n"
            "2. Settings → Integrations → copy Personal API token\n"
            "3. Paste into config.py → APIFY_API_TOKEN"
        )
    return ApifyClient(APIFY_API_TOKEN)


# ── Helpers ────────────────────────────────────────────────────────────────

def make_job_id(source: str, identifier: str) -> str:
    return hashlib.md5(f"{source}:{identifier}".encode()).hexdigest()[:16]


def score_job(title: str, description: str) -> int:
    text  = (title + " " + description).lower()
    score = 0
    for kw in KEYWORDS_REQUIRED:
        if kw.lower() in text:
            score += 7
    for t in JOB_TITLES:
        if t.lower() in title.lower():
            score += 15
            break
    return max(0, min(100, score))


def is_too_senior(title: str, description: str = "") -> bool:
    """Return True if the title/desc signals a senior role."""
    text = (title + " " + description[:500]).lower()
    return any(kw.lower() in text for kw in SENIORITY_EXCLUDE_KEYWORDS)


def is_usa(location: str) -> bool:
    if not location:
        return True   # unknown → keep, let user filter manually
    loc = location.lower()
    if "remote" in loc:
        return True
    usa = [
        "united states", ", us", "usa", "u.s.", ", ny", ", ca", ", tx",
        ", wa", ", il", ", ma", ", nc", ", ga", ", co", ", fl", ", az",
        "new york", "san francisco", "seattle", "chicago", "boston",
        "austin", "charlotte", "atlanta", "denver", "dallas", "houston",
        "los angeles", "portland", "washington dc", "philadelphia",
    ]
    return any(s in loc for s in usa)


# ── LinkedIn scraper ───────────────────────────────────────────────────────

def scrape_linkedin(client, status_cb=None) -> list:
    """
    Uses worldunboxer/rapid-linkedin-scraper (free).
    Input: job_title, location, jobs_entries, experience_level, job_post_time
    experience_level "2" = Entry level
    """
    jobs = []

    for title in JOB_TITLES:
        if status_cb:
            status_cb(f"🔍 LinkedIn: '{title}'...")
        try:
            run = client.actor("worldunboxer/rapid-linkedin-scraper").call(
                run_input={
                    "job_title"       : title,
                    "location"        : "United States",
                    "jobs_entries"    : MAX_JOBS_PER_BOARD,
                    "experience_level": LINKEDIN_EXP_ENTRY,
                    "job_post_time"   : LINKEDIN_TIME,
                }
            )

            dataset_id = run.get("defaultDatasetId")
            if not dataset_id:
                if status_cb:
                    status_cb(f"   ⚠️ No dataset returned for '{title}'")
                continue

            for item in client.dataset(dataset_id).iterate_items():
                try:
                    # Field names from worldunboxer actor
                    job_url   = (item.get("job_url") or item.get("url") or
                                 item.get("jobUrl") or "")
                    job_title = (item.get("job_title") or item.get("title") or title)
                    company   = (item.get("company_name") or item.get("company") or "Unknown")
                    location  = (item.get("job_location") or item.get("location") or "")
                    desc      = (item.get("job_description") or item.get("description") or "")
                    salary      = str(item.get("salary") or "")
                    job_type    = str(item.get("employment_type") or item.get("jobType") or "Full-time")
                    date_posted = str(item.get("date_posted") or item.get("postedAt") or
                                      item.get("listed_at") or item.get("publishedAt") or "")

                    if not job_url:
                        continue
                    if not is_usa(location):
                        continue
                    if is_too_senior(job_title):
                        continue

                    job_id = make_job_id("linkedin", job_url)
                    if job_exists(job_id):
                        continue

                    score = score_job(job_title, desc)
                    if score < MIN_MATCH_SCORE:
                        continue

                    job = {
                        "job_id"          : job_id,
                        "title"           : job_title.strip(),
                        "company"         : company.strip(),
                        "location"        : location.strip(),
                        "job_type"        : job_type,
                        "experience_level": "Entry Level",
                        "salary"          : salary,
                        "description"     : desc[:8000],
                        "url"             : job_url,
                        "source"          : "linkedin",
                        "match_score"     : score,
                        "date_found"      : datetime.now().isoformat(),
                        "date_posted"     : date_posted,
                    }
                    if insert_job(job):
                        jobs.append(job)

                except Exception as e:
                    logger.warning(f"LinkedIn item error: {e}")
                    continue

        except Exception as e:
            err = str(e)
            logger.error(f"LinkedIn actor error for '{title}': {err}")
            if status_cb:
                status_cb(f"   ⚠️ LinkedIn '{title}' error: {err[:120]}")
            continue

    if status_cb:
        status_cb(f"✅ LinkedIn: {len(jobs)} new jobs added")
    return jobs


# ── Indeed scraper ────────────────────────────────────────────────────────

def scrape_indeed(client, status_cb=None) -> list:
    """
    Uses george.the.developer/indeed-job-scraper (free).
    Input: searchTerms (array), location, maxResults, country
    """
    jobs = []

    # Batch job titles into groups of 3 to reduce actor runs
    batch_size = 3
    batches = [JOB_TITLES[i:i+batch_size] for i in range(0, len(JOB_TITLES), batch_size)]

    for batch in batches:
        if status_cb:
            status_cb(f"🔍 Indeed: {', '.join(batch)}...")
        try:
            run = client.actor("george.the.developer/indeed-job-scraper").call(
                run_input={
                    "searchTerms": batch,
                    "location"   : "United States",
                    "maxResults" : MAX_JOBS_PER_BOARD,
                    "country"    : "us",
                }
            )

            dataset_id = run.get("defaultDatasetId")
            if not dataset_id:
                if status_cb:
                    status_cb(f"   ⚠️ No dataset returned")
                continue

            for item in client.dataset(dataset_id).iterate_items():
                try:
                    job_url   = (item.get("url") or item.get("jobUrl") or
                                 item.get("applyUrl") or "")
                    job_title = (item.get("title") or item.get("positionName") or "")
                    company   = (item.get("company") or item.get("companyName") or "Unknown")
                    location  = (item.get("location") or item.get("jobLocation") or "")
                    desc      = (item.get("description") or item.get("jobDescription") or "")
                    salary    = str(item.get("salary") or item.get("salaryRange") or "")
                    job_type    = str(item.get("jobType") or item.get("employmentType") or "Full-time")
                    date_posted = str(item.get("date") or item.get("datePosted") or
                                      item.get("postedAt") or item.get("publishedAt") or "")

                    if not job_url or not job_title:
                        continue
                    if not is_usa(location):
                        continue
                    if is_too_senior(job_title):
                        continue

                    job_id = make_job_id("indeed", job_url)
                    if job_exists(job_id):
                        continue

                    score = score_job(job_title, desc)
                    if score < MIN_MATCH_SCORE:
                        continue

                    job = {
                        "job_id"          : job_id,
                        "title"           : job_title.strip(),
                        "company"         : company.strip(),
                        "location"        : location.strip(),
                        "job_type"        : job_type,
                        "experience_level": "Entry Level",
                        "salary"          : salary,
                        "description"     : desc[:8000],
                        "url"             : job_url,
                        "source"          : "indeed",
                        "match_score"     : score,
                        "date_found"      : datetime.now().isoformat(),
                        "date_posted"     : date_posted,
                    }
                    if insert_job(job):
                        jobs.append(job)

                except Exception as e:
                    logger.warning(f"Indeed item error: {e}")
                    continue

        except Exception as e:
            err = str(e)
            logger.error(f"Indeed actor error: {err}")
            if status_cb:
                status_cb(f"   ⚠️ Indeed error: {err[:120]}")
            continue

    if status_cb:
        status_cb(f"✅ Indeed: {len(jobs)} new jobs added")
    return jobs


# ── Main entry ────────────────────────────────────────────────────────────

def scrape_jobs(status_cb=None, boards: dict = None) -> dict:
    """
    Run all enabled scrapers via Apify free actors.
    boards: optional override e.g. {"linkedin": True, "indeed": False}
    Returns {board: [jobs]} dict.
    """
    client  = get_apify_client()
    enabled = boards or JOB_BOARDS
    results = {}

    if enabled.get("linkedin"):
        results["linkedin"] = scrape_linkedin(client, status_cb)
    if enabled.get("indeed"):
        results["indeed"] = scrape_indeed(client, status_cb)

    total = sum(len(v) for v in results.values())
    if status_cb:
        status_cb(f"🎉 Total new jobs added to your board: {total}")
    return results
