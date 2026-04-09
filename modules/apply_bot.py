"""
modules/apply_bot.py — Playwright-based job application bot
Handles LinkedIn Easy Apply, Indeed Apply, and direct portal applications.
"""

import asyncio
import logging
from pathlib import Path
from datetime import datetime

from playwright.async_api import async_playwright, Page

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import (YOUR_NAME, YOUR_EMAIL, YOUR_PHONE, YOUR_LOCATION,
                    YOUR_LINKEDIN, YOUR_GITHUB)
from modules.database import update_job_status, insert_application

logger = logging.getLogger(__name__)


# ── Helpers ────────────────────────────────────────────────────────────────

async def _type_if_empty(page: Page, selector: str, value: str):
    """Fill an input only if it's currently empty."""
    try:
        el = await page.query_selector(selector)
        if el:
            current = await el.input_value()
            if not current.strip():
                await el.fill(value)
    except Exception:
        pass


async def _select_if_present(page: Page, selector: str, value: str):
    try:
        el = await page.query_selector(selector)
        if el:
            await el.select_option(label=value)
    except Exception:
        pass


async def _upload_file(page: Page, selector: str, file_path: Path):
    try:
        el = await page.query_selector(selector)
        if el and file_path.exists():
            await el.set_input_files(str(file_path))
    except Exception as e:
        logger.warning(f"File upload failed: {e}")


# ── LinkedIn Easy Apply ────────────────────────────────────────────────────

async def apply_linkedin(page: Page, job: dict,
                          resume_path: Path, cover_letter_path: Path) -> dict:
    """
    Attempt LinkedIn Easy Apply.
    Returns: {"success": bool, "method": str, "notes": str}
    """
    result = {"success": False, "method": "linkedin-easy-apply", "notes": ""}

    try:
        await page.goto(job["url"], timeout=30000)
        await asyncio.sleep(2)

        # Look for Easy Apply button
        easy_btn = await page.query_selector(
            "button[data-control-name='jobdetails_topcard_inapply'], "
            ".jobs-apply-button--top-card, "
            "button:has-text('Easy Apply')"
        )

        if not easy_btn:
            result["notes"] = "No Easy Apply button — requires external portal"
            return result

        await easy_btn.click()
        await asyncio.sleep(2)

        # Multi-step form loop
        for step in range(10):
            # Fill phone if empty
            await _type_if_empty(page,
                "input[id*='phone'], input[name*='phone'], input[aria-label*='Phone']",
                YOUR_PHONE.replace("+1 ", "").replace("(", "").replace(")", "").replace(" ", "").replace("-", "")
            )

            # Upload resume
            await _upload_file(page,
                "input[type='file'][name*='resume'], input[type='file']",
                resume_path
            )

            # Handle yes/no questions (default to No for sponsorship, Yes for authorization)
            sponsorship_q = await page.query_selector(
                "label:has-text('sponsorship'), fieldset:has-text('sponsorship')"
            )
            if sponsorship_q:
                no_btn = await page.query_selector(
                    "input[type='radio'][value='No'], label:has-text('No')"
                )
                if no_btn:
                    await no_btn.click()

            auth_q = await page.query_selector(
                "label:has-text('authorized to work'), fieldset:has-text('authorized')"
            )
            if auth_q:
                yes_btn = await page.query_selector(
                    "input[type='radio'][value='Yes'], label:has-text('Yes')"
                )
                if yes_btn:
                    await yes_btn.click()

            # Next / Review / Submit button
            next_btn = await page.query_selector(
                "button[aria-label='Continue to next step'], "
                "button[aria-label='Review your application'], "
                "button:has-text('Next'), button:has-text('Review')"
            )
            submit_btn = await page.query_selector(
                "button[aria-label='Submit application'], "
                "button:has-text('Submit application')"
            )

            if submit_btn:
                await submit_btn.click()
                await asyncio.sleep(2)
                result["success"] = True
                result["notes"]   = "LinkedIn Easy Apply submitted"
                break
            elif next_btn:
                await next_btn.click()
                await asyncio.sleep(1.5)
            else:
                result["notes"] = f"Stopped at step {step+1} — unknown form state"
                break

    except Exception as e:
        result["notes"] = f"Error during Easy Apply: {e}"
        logger.error(f"LinkedIn apply error: {e}")

    return result


# ── Indeed Apply ───────────────────────────────────────────────────────────

async def apply_indeed(page: Page, job: dict,
                        resume_path: Path, cover_letter_path: Path) -> dict:
    result = {"success": False, "method": "indeed-apply", "notes": ""}

    try:
        await page.goto(job["url"], timeout=30000)
        await asyncio.sleep(2)

        apply_btn = await page.query_selector(
            "button#indeedApplyButton, a[id*='apply'], button:has-text('Apply now')"
        )
        if not apply_btn:
            result["notes"] = "No direct apply button found"
            return result

        await apply_btn.click()
        await asyncio.sleep(3)

        # Fill standard fields
        await _type_if_empty(page, "input[name='applicant.name']", YOUR_NAME)
        await _type_if_empty(page, "input[name='applicant.email']", YOUR_EMAIL)
        await _type_if_empty(page, "input[name='applicant.phoneNumber']", YOUR_PHONE)

        # Upload resume
        await _upload_file(page, "input[name='resume'], input[type='file']", resume_path)

        await asyncio.sleep(1)

        # Continue through steps
        for step in range(8):
            cont_btn = await page.query_selector(
                "button[type='submit']:has-text('Continue'), "
                "button:has-text('Continue'), button:has-text('Submit')"
            )
            if cont_btn:
                text = (await cont_btn.inner_text()).strip().lower()
                if "submit" in text:
                    await cont_btn.click()
                    await asyncio.sleep(2)
                    result["success"] = True
                    result["notes"]   = "Indeed application submitted"
                    break
                else:
                    await cont_btn.click()
                    await asyncio.sleep(1.5)
            else:
                break

    except Exception as e:
        result["notes"] = f"Indeed apply error: {e}"

    return result


# ── Generic Portal Apply ───────────────────────────────────────────────────

async def apply_portal(page: Page, job: dict,
                        resume_path: Path, cover_letter_path: Path) -> dict:
    """
    Open the job URL and attempt to fill a generic Workday / Greenhouse / Lever form.
    These vary widely; the bot fills what it can and flags what needs manual review.
    """
    result = {"success": False, "method": "portal", "notes": ""}

    try:
        await page.goto(job["url"], timeout=30000)
        await asyncio.sleep(3)

        # Workday
        if "myworkdayjobs" in page.url or "workday" in page.url:
            result["notes"] = "Workday portal detected — filling common fields"
            await _type_if_empty(page, "input[data-automation-id='legalName']", YOUR_NAME)
            await _type_if_empty(page, "input[data-automation-id='email']", YOUR_EMAIL)
            await _type_if_empty(page, "input[data-automation-id='phone']", YOUR_PHONE)

        # Greenhouse
        elif "greenhouse.io" in page.url or "boards.greenhouse.io" in page.url:
            result["notes"] = "Greenhouse portal detected"
            await _type_if_empty(page, "input#first_name", YOUR_NAME.split()[0])
            await _type_if_empty(page, "input#last_name",  YOUR_NAME.split()[-1])
            await _type_if_empty(page, "input#email",      YOUR_EMAIL)
            await _type_if_empty(page, "input#phone",      YOUR_PHONE)
            await _upload_file(page, "input#resume", resume_path)

        # Lever
        elif "jobs.lever.co" in page.url or "lever.co" in page.url:
            result["notes"] = "Lever portal detected"
            await _type_if_empty(page, "input[name='name']",  YOUR_NAME)
            await _type_if_empty(page, "input[name='email']", YOUR_EMAIL)
            await _type_if_empty(page, "input[name='phone']", YOUR_PHONE)
            await _upload_file(page, "input[name='resume']", resume_path)

        else:
            result["notes"] = "Unknown portal — opened in browser for manual review"

        result["success"] = False  # Always require user review for portals
        result["notes"]  += " | Please review and submit manually."

    except Exception as e:
        result["notes"] = f"Portal error: {e}"

    return result


# ── Main Apply Dispatcher ──────────────────────────────────────────────────

async def run_apply(job: dict, resume_path: Path, cover_letter_path: Path) -> dict:
    """
    Smart dispatcher — chooses the right apply method based on job source.
    Always runs in headed mode so user can intervene.
    """
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, slow_mo=300)
        context = await browser.new_context()
        page    = await context.new_page()

        source = job.get("source", "")

        if source == "linkedin":
            result = await apply_linkedin(page, job, resume_path, cover_letter_path)
        elif source == "indeed":
            result = await apply_indeed(page, job, resume_path, cover_letter_path)
        else:
            result = await apply_portal(page, job, resume_path, cover_letter_path)

        # Record in DB regardless of outcome
        app_record = {
            "job_id"             : job["job_id"],
            "resume_path"        : str(resume_path),
            "cover_letter_path"  : str(cover_letter_path),
            "jd_path"            : str(Path(str(resume_path)).parent / "job_description.txt"),
            "ai_summary"         : "",
            "tailoring_notes"    : "",
            "applied_at"         : datetime.now().isoformat(),
            "application_method" : result["method"],
            "confirmation_number": "",
            "gmail_thread_id"    : "",
        }
        insert_application(app_record)

        status = "applied" if result["success"] else "ready"
        update_job_status(job["job_id"], status, result["notes"])

        await asyncio.sleep(3)
        await browser.close()

    return result


def apply_to_job(job: dict, resume_path: Path, cover_letter_path: Path) -> dict:
    """Sync wrapper for Streamlit."""
    return asyncio.run(run_apply(job, resume_path, cover_letter_path))
