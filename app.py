"""
app.py — Job Search Automation Dashboard
Run with: streamlit run app.py
"""

import logging
import sys
from datetime import datetime
from pathlib import Path

import streamlit as st
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))

from config import (YOUR_NAME, MASTER_RESUME, AI_PROVIDER, OLLAMA_MODEL,
                    APPLICATIONS, JOB_DESC_DIR, APIFY_API_TOKEN,
                    APIFY_SCHEDULE_CRON, JOB_BOARDS)
from modules.database import (init_db, get_jobs, get_job, get_stats,
                               update_job_status, update_job_notes,
                               get_timeline, delete_job)
from modules.ai_tailor import (tailor_resume, generate_cover_letter,
                               analyze_jd, extract_resume_text, call_llm)
from modules.resume_generator import (generate_tailored_resume,
                                      generate_cover_letter_docx)

st.set_page_config(
    page_title="Job Search Automation",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded"
)

init_db()
logging.basicConfig(level=logging.INFO)

st.markdown("""
<style>
.metric-card {
    background: #f0f4f8; border-radius: 10px;
    padding: 16px 20px; text-align: center;
    border-left: 4px solid #2E75B6;
}
.metric-label { font-size:12px; color:#666; font-weight:600; text-transform:uppercase; }
.metric-value { font-size:28px; font-weight:700; color:#1F4E79; }
.status-chip {
    display:inline-block; padding:3px 10px; border-radius:12px;
    font-size:12px; font-weight:600;
}
</style>
""", unsafe_allow_html=True)


# ── Sidebar ───────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown(f"### 🎯 {YOUR_NAME}")
    st.markdown("**Job Search Automation**")
    st.divider()

    page = st.radio("Navigate", [
        "📊 Dashboard",
        "🔍 Search Jobs",
        "📋 Job Board",
        "🤖 AI Tailor",
        "📨 Applications",
        "📧 Gmail Tracker",
        "⚙️ Settings",
    ])

    st.divider()

    # Apify status
    if APIFY_API_TOKEN:
        st.success("✅ Apify connected")
    else:
        st.error("❌ Apify token missing\nAdd it in ⚙️ Settings")

    # AI status
    if AI_PROVIDER == "ollama":
        try:
            import requests as _req
            _req.get("http://localhost:11434", timeout=2)
            st.success(f"✅ Ollama ({OLLAMA_MODEL})")
        except Exception:
            st.error("❌ Ollama offline\nRun: `ollama serve`")

    if MASTER_RESUME.exists():
        st.success("✅ Master resume loaded")
    else:
        st.error("❌ Master resume missing")

    stats = get_stats()
    st.divider()
    st.markdown(f"**Total jobs tracked:** {stats['total']}")


# ═══════════════════════════════════════════════════════════════════════════
# DASHBOARD
# ═══════════════════════════════════════════════════════════════════════════
if page == "📊 Dashboard":
    st.title("📊 Job Search Dashboard")
    stats = get_stats()

    cols = st.columns(6)
    for col, (label, key, color) in zip(cols, [
        ("New", "new", "#1565c0"), ("Ready", "ready", "#283593"),
        ("Applied", "applied", "#2e7d32"), ("Interview", "interview", "#e65100"),
        ("Offers", "offer", "#6a1b9a"), ("Rejected", "rejected", "#880e4f"),
    ]):
        with col:
            st.markdown(f"""
            <div class="metric-card">
                <div class="metric-label">{label}</div>
                <div class="metric-value">{stats[key]}</div>
            </div>""", unsafe_allow_html=True)

    st.divider()
    col1, col2 = st.columns([2, 1])

    with col1:
        st.subheader("Recent Activity")
        timeline = get_timeline()
        if timeline:
            for event in timeline[:15]:
                dt = event["changed_at"][:16].replace("T", " ")
                st.markdown(
                    f"`{dt}` **{event['title']}** @ {event['company']} "
                    f"→ `{event['status']}`"
                    + (f"  _{event['note'][:60]}_" if event["note"] else "")
                )
        else:
            st.info("No activity yet. Add your Apify token in ⚙️ Settings then search for jobs!")

    with col2:
        st.subheader("Pipeline")
        df = pd.DataFrame([
            {"Stage": k, "Count": v} for k, v in {
                "New": stats["new"], "Tailoring": stats["tailoring"],
                "Ready": stats["ready"], "Applied": stats["applied"],
                "Interview": stats["interview"], "Offer": stats["offer"],
            }.items()
        ])
        st.bar_chart(df.set_index("Stage"))


# ═══════════════════════════════════════════════════════════════════════════
# SEARCH JOBS
# ═══════════════════════════════════════════════════════════════════════════
elif page == "🔍 Search Jobs":
    st.title("🔍 Search Jobs")

    if not APIFY_API_TOKEN:
        st.error("⚠️ Apify API token not set. Go to **⚙️ Settings** → Apify and paste your token first.")
        st.stop()

    st.info(
        "Jobs are scraped via **Apify cloud** — no browser opens, no login needed. "
        "Results are filtered to **USA only** and **entry level (0–2 years)**.",
        icon="ℹ️"
    )

    # Board + experience selector
    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**Job boards:**")
        boards_sel = {}
        for board, default in JOB_BOARDS.items():
            boards_sel[board] = st.checkbox(board.capitalize(), value=default, key=f"board_{board}")

    with col2:
        st.markdown("**Experience filter:**")
        exp_filter = st.selectbox(
            "Show results for:",
            ["Entry level only (0–2 yrs)", "All levels (no filter)"],
            index=0
        )
        st.markdown("**Location filter:**")
        loc_filter = st.selectbox(
            "Location:",
            ["USA only (includes Remote)", "Remote only", "On-site USA only"],
            index=0
        )

    st.divider()

    # Manual add
    with st.expander("➕ Add a job manually"):
        with st.form("manual_job"):
            m_title   = st.text_input("Job title *")
            m_company = st.text_input("Company *")
            m_url     = st.text_input("Job URL")
            m_desc    = st.text_area("Paste job description", height=120)
            m_source  = st.selectbox("Source", ["linkedin","indeed","glassdoor","other"])
            if st.form_submit_button("Add Job"):
                if m_title and m_company:
                    import hashlib
                    from modules.database import insert_job
                    jid = hashlib.md5(f"{m_source}:{m_url or m_title+m_company}".encode()).hexdigest()[:16]
                    job = {
                        "job_id": jid, "title": m_title, "company": m_company,
                        "location": "United States", "job_type": "Full-time",
                        "experience_level": "Entry Level", "salary": "",
                        "description": m_desc, "url": m_url, "source": m_source,
                        "match_score": 60, "date_found": datetime.now().isoformat()
                    }
                    if insert_job(job):
                        st.success(f"✅ Added: {m_title} @ {m_company}")
                    else:
                        st.warning("Job already exists in database.")

    # Scrape button
    if st.button("🚀 Start Scraping Now", type="primary", use_container_width=True):
        log_area   = st.empty()
        log_lines  = []

        def update_status(msg):
            log_lines.append(msg)
            log_area.code("\n".join(log_lines[-25:]))

        with st.spinner("Fetching jobs from Apify cloud..."):
            try:
                from modules.scraper import scrape_jobs
                results = scrape_jobs(
                    status_cb=update_status,
                    boards={b: v for b, v in boards_sel.items()}
                )
                total = sum(len(v) for v in results.values())
                st.success(f"✅ Done! **{total} new jobs** added to your board.")
                for board, jobs in results.items():
                    if jobs:
                        st.write(f"  • {board.capitalize()}: {len(jobs)} new jobs")
            except ValueError as e:
                st.error(str(e))
            except Exception as e:
                import traceback
                st.error(f"Scraping error: {e}")
                st.code(traceback.format_exc())

    # Schedule status
    st.divider()
    st.subheader("⏰ Daily Auto-Scrape Schedule")

    if st.button("🔄 Check Schedule Status"):
        try:
            from modules.scheduler import get_schedule_status, get_last_runs
            schedules = get_schedule_status()
            if schedules:
                for s in schedules:
                    enabled = "✅ Active" if s["is_enabled"] else "⏸️ Paused"
                    next_run = s["next_run"][:16] if s["next_run"] != "Unknown" else "Unknown"
                    st.markdown(f"**{s['board'].capitalize()}** — {enabled} | "
                                f"Cron: `{s['cron']}` | Next run: `{next_run}` UTC")
            else:
                st.warning("No schedules set up yet. Go to **⚙️ Settings → Scheduler** to create them.")

            st.markdown("**Last 10 Apify runs:**")
            runs = get_last_runs()
            if runs:
                df = pd.DataFrame(runs)
                st.dataframe(df[["board","status","started_at","finished_at","items"]],
                             use_container_width=True)
        except Exception as e:
            st.error(f"Error fetching schedule status: {e}")


# ═══════════════════════════════════════════════════════════════════════════
# JOB BOARD
# ═══════════════════════════════════════════════════════════════════════════
elif page == "📋 Job Board":
    st.title("📋 Job Board")

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        filter_status = st.selectbox("Status", ["all","new","reviewed","tailoring",
                                                 "ready","applied","interview",
                                                 "rejected","offer","ghosted"])
    with col2:
        filter_source = st.selectbox("Source", ["all","linkedin","indeed","glassdoor","other"])
    with col3:
        search_q = st.text_input("Search title / company", "")
    with col4:
        sort_by = st.selectbox("Sort by", ["Date Posted ↓","Date Found ↓","Match Score ↓","Company ↑"])

    status_arg = None if filter_status == "all" else filter_status
    source_arg = None if filter_source == "all" else filter_source
    jobs = get_jobs(status=status_arg, source=source_arg, limit=300)

    if search_q:
        q = search_q.lower()
        jobs = [j for j in jobs if q in j["title"].lower() or q in j["company"].lower()]
    if sort_by == "Date Posted ↓":
        # Sort by actual posting date; fall back to date_found if date_posted missing
        def posted_key(j):
            dp = j.get("date_posted", "") or ""
            df = j.get("date_found", "") or ""
            return dp if dp else df
        jobs = sorted(jobs, key=posted_key, reverse=True)
    elif sort_by == "Date Found ↓":
        jobs = sorted(jobs, key=lambda x: x.get("date_found",""), reverse=True)
    elif sort_by == "Company ↑":
        jobs = sorted(jobs, key=lambda x: x.get("company","").lower())

    st.markdown(f"**{len(jobs)} jobs**")

    if not jobs:
        st.info("No jobs found. Use **🔍 Search Jobs** to scrape listings!")
    else:
        for job in jobs:
            score = job.get("match_score", 0)
            icon  = "🟢" if score >= 70 else "🟡" if score >= 50 else "🔴"
            with st.expander(
                f"{icon} **{job['title']}** @ {job['company']}  |  "
                f"{job.get('location','?')}  |  `{job['status'].upper()}`"
            ):
                col1, col2 = st.columns([3, 1])
                with col1:
                    date_posted = job.get("date_posted","") or ""
                    date_label  = f"**Posted:** {date_posted[:10]}  " if date_posted else ""
                    st.markdown(
                        f"**Source:** {job['source'].capitalize()}  "
                        f"**Score:** {score}/100  "
                        f"**Level:** {job.get('experience_level','?')}  "
                        + date_label +
                        f"**Found:** {str(job.get('date_found',''))[:10]}"
                    )
                    if job.get("salary"):
                        st.markdown(f"**Salary:** {job['salary']}")
                    if job.get("url"):
                        st.markdown(f"[🔗 Open job posting]({job['url']})")
                    if job.get("description"):
                        with st.expander("📄 Job Description"):
                            st.text(job["description"][:3000])

                with col2:
                    status_opts = ["new","reviewed","tailoring","ready","applied",
                                   "interview","rejected","offer","ghosted"]
                    cur_idx = status_opts.index(job["status"]) if job["status"] in status_opts else 0
                    new_status = st.selectbox("Status", status_opts,
                                              index=cur_idx, key=f"s_{job['job_id']}")
                    if st.button("Update", key=f"u_{job['job_id']}"):
                        update_job_status(job["job_id"], new_status)
                        st.success("Updated!")
                        st.rerun()
                    if st.button("🤖 Tailor", key=f"t_{job['job_id']}", type="primary"):
                        st.session_state["tailor_job_id"] = job["job_id"]
                        st.rerun()
                    if st.button("🗑️ Delete", key=f"d_{job['job_id']}"):
                        delete_job(job["job_id"])
                        st.rerun()

                notes = st.text_area("Notes", value=job.get("notes","") or "",
                                     key=f"n_{job['job_id']}", height=60)
                if st.button("Save notes", key=f"sn_{job['job_id']}"):
                    update_job_notes(job["job_id"], notes)
                    st.success("Saved!")


# ═══════════════════════════════════════════════════════════════════════════
# AI TAILOR
# ═══════════════════════════════════════════════════════════════════════════
elif page == "🤖 AI Tailor":
    st.title("🤖 AI Resume & Cover Letter Tailor")

    job_id_default = st.session_state.get("tailor_job_id", "")
    jobs = get_jobs(status="reviewed") + get_jobs(status="new") + get_jobs(status="tailoring")
    job_options = {f"{j['title']} @ {j['company']} [{j['job_id']}]": j["job_id"] for j in jobs}

    if not job_options:
        st.info("No jobs to tailor. Add jobs via **🔍 Search Jobs** or **📋 Job Board** first.")
    else:
        default_key = next((k for k,v in job_options.items() if v == job_id_default),
                            list(job_options.keys())[0])
        selected_key = st.selectbox("Select job:", list(job_options.keys()),
                                     index=list(job_options.keys()).index(default_key))
        job_id = job_options[selected_key]
        job    = get_job(job_id)

        if job:
            col1, col2 = st.columns(2)
            with col1:
                st.markdown(f"**Company:** {job['company']}")
                st.markdown(f"**Title:** {job['title']}")
                st.markdown(f"**Location:** {job.get('location','?')}")
                if job.get("url"):
                    st.markdown(f"[🔗 Job Posting]({job['url']})")
            with col2:
                st.markdown(f"**Source:** {job['source']}")
                st.markdown(f"**Match Score:** {job.get('match_score',0)}/100")
                st.markdown(f"**Experience Level:** {job.get('experience_level','?')}")

            jd = st.text_area("Job Description (editable):",
                               value=job.get("description",""), height=200)

            st.divider()
            col_a, col_b = st.columns(2)

            with col_a:
                if st.button("🔍 Analyze JD", use_container_width=True):
                    if not jd.strip():
                        st.error("Add a job description first.")
                    else:
                        with st.spinner("Analyzing..."):
                            try:
                                analysis = analyze_jd(jd, job["title"])
                                st.session_state[f"analysis_{job_id}"] = analysis
                            except Exception as e:
                                st.error(f"Analysis failed: {e}")

            analysis = st.session_state.get(f"analysis_{job_id}")
            if analysis:
                with st.expander("📊 JD Analysis", expanded=True):
                    rec   = analysis.get("apply_recommendation","?")
                    color = "green" if "Yes" in rec else "orange" if "Maybe" in rec else "red"
                    st.markdown(f"**Recommendation:** :{color}[{rec}]")
                    st.markdown(f"**Reason:** {analysis.get('reason','')}")
                    c1, c2 = st.columns(2)
                    with c1:
                        st.markdown("**Required:**")
                        for s in analysis.get("required_skills",[]):
                            st.markdown(f"  • {s}")
                    with c2:
                        st.markdown("**Nice to have:**")
                        for s in analysis.get("nice_to_have",[]):
                            st.markdown(f"  • {s}")
                    if analysis.get("red_flags"):
                        st.warning("⚠️ " + ", ".join(analysis["red_flags"]))

            with col_b:
                if st.button("🚀 Generate Tailored Resume + Cover Letter",
                              type="primary", use_container_width=True):
                    if not jd.strip():
                        st.error("Add a job description first.")
                    elif not MASTER_RESUME.exists():
                        st.error("Master resume not found!")
                    else:
                        update_job_status(job_id, "tailoring", "AI tailoring started")
                        with st.spinner("AI tailoring in progress... (~60 sec)"):
                            try:
                                master_text = extract_resume_text(MASTER_RESUME)
                                tailoring   = tailor_resume(master_text, jd,
                                                             job["title"], job["company"])
                                st.session_state[f"tailoring_{job_id}"] = tailoring
                                st.session_state[f"jd_{job_id}"]        = jd
                                cl_text = generate_cover_letter(
                                    master_text, jd, job["title"], job["company"], tailoring
                                )
                                st.session_state[f"cl_{job_id}"] = cl_text
                                update_job_status(job_id, "ready", "Tailoring complete")
                                st.success("✅ Done!")
                            except Exception as e:
                                st.error(f"Tailoring failed: {e}")
                                update_job_status(job_id, "reviewed", f"Error: {e}")

            tailoring = st.session_state.get(f"tailoring_{job_id}")
            cl_text   = st.session_state.get(f"cl_{job_id}", "")

            if tailoring:
                st.divider()
                st.subheader("📝 Review & Edit Before Saving")
                tab1, tab2, tab3 = st.tabs(["📄 Resume", "✉️ Cover Letter", "📊 AI Notes"])

                with tab1:
                    new_summary = st.text_area("Tailored summary:",
                                               value=tailoring.get("summary",""),
                                               height=120, key=f"sum_{job_id}")
                    tailoring["summary"] = new_summary
                    st.markdown("**Featured projects (most relevant first):**")
                    for i, p in enumerate(tailoring.get("projects_to_feature",[])):
                        st.markdown(f"  {i+1}. {p}")
                    st.markdown("**Keywords woven in:** " + ", ".join(tailoring.get("keywords_added",[])))

                with tab2:
                    edited_cl = st.text_area("Cover letter (editable):",
                                              value=cl_text, height=400, key=f"cl_{job_id}_edit")
                    st.session_state[f"cl_{job_id}"] = edited_cl

                with tab3:
                    st.markdown(f"**ATS Match Score:** {tailoring.get('match_score',0)}/100")
                    st.markdown(f"**Notes:** {tailoring.get('tailoring_notes','')}")

                st.divider()
                c1, c2, c3 = st.columns(3)
                with c1:
                    if st.button("💾 Save Resume DOCX", type="primary", use_container_width=True):
                        with st.spinner("Generating..."):
                            try:
                                rp = generate_tailored_resume(tailoring, job["title"],
                                                               job["company"], job_id)
                                st.session_state[f"resume_path_{job_id}"] = str(rp)
                                jd_path = rp.parent / "job_description.txt"
                                jd_path.write_text(st.session_state.get(f"jd_{job_id}",""))
                                with open(rp,"rb") as f:
                                    st.download_button("⬇️ Download Resume", f.read(),
                                                       rp.name, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
                                st.success(f"Saved: {rp.name}")
                            except Exception as e:
                                st.error(f"Error: {e}")

                with c2:
                    if st.button("💾 Save Cover Letter DOCX", use_container_width=True):
                        with st.spinner("Generating..."):
                            try:
                                edited = st.session_state.get(f"cl_{job_id}", cl_text)
                                out_dir = None
                                rp_str  = st.session_state.get(f"resume_path_{job_id}")
                                if rp_str:
                                    out_dir = Path(rp_str).parent
                                clp = generate_cover_letter_docx(
                                    edited, job["title"], job["company"], job_id, out_dir)
                                st.session_state[f"cl_path_{job_id}"] = str(clp)
                                with open(clp,"rb") as f:
                                    st.download_button("⬇️ Download Cover Letter", f.read(),
                                                       clp.name, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
                                st.success(f"Saved: {clp.name}")
                            except Exception as e:
                                st.error(f"Error: {e}")

                with c3:
                    resume_ready = bool(st.session_state.get(f"resume_path_{job_id}"))
                    cl_ready     = bool(st.session_state.get(f"cl_path_{job_id}"))
                    if resume_ready and cl_ready:
                        if st.button("🚀 Apply Now!", type="primary", use_container_width=True):
                            st.session_state["apply_job_id"] = job_id
                            st.info("Go to **📨 Applications** to submit.")
                    else:
                        st.button("🚀 Apply Now!", disabled=True, use_container_width=True,
                                   help="Save resume and cover letter first")


# ═══════════════════════════════════════════════════════════════════════════
# APPLICATIONS
# ═══════════════════════════════════════════════════════════════════════════
elif page == "📨 Applications":
    st.title("📨 Submit Applications")

    ready_jobs = get_jobs(status="ready")
    if not ready_jobs:
        st.info("No jobs ready to apply. Tailor a resume in **🤖 AI Tailor** first.")
    else:
        apply_job_id = st.session_state.get("apply_job_id","")
        job_options  = {f"{j['title']} @ {j['company']}": j["job_id"] for j in ready_jobs}
        default_key  = next((k for k,v in job_options.items() if v == apply_job_id),
                             list(job_options.keys())[0])
        sel    = st.selectbox("Select job:", list(job_options.keys()),
                               index=list(job_options.keys()).index(default_key))
        job_id = job_options[sel]
        job    = get_job(job_id)

        if job:
            st.markdown(f"### {job['title']} @ {job['company']}")
            if job.get("url"):
                st.markdown(f"**URL:** [{job['url']}]({job['url']})")

            resume_path = st.session_state.get(f"resume_path_{job_id}","")
            cl_path     = st.session_state.get(f"cl_path_{job_id}","")

            col1, col2 = st.columns(2)
            with col1:
                st.markdown("**Resume:**")
                if resume_path and Path(resume_path).exists():
                    st.success(f"✅ {Path(resume_path).name}")
                else:
                    up = st.file_uploader("Upload tailored resume", type="docx", key="ru")
                    if up:
                        sp = APPLICATIONS / f"{job_id}_resume.docx"
                        sp.write_bytes(up.read())
                        resume_path = str(sp)

            with col2:
                st.markdown("**Cover Letter:**")
                if cl_path and Path(cl_path).exists():
                    st.success(f"✅ {Path(cl_path).name}")
                else:
                    up2 = st.file_uploader("Upload cover letter", type="docx", key="cu")
                    if up2:
                        sp2 = APPLICATIONS / f"{job_id}_coverletter.docx"
                        sp2.write_bytes(up2.read())
                        cl_path = str(sp2)

            st.divider()
            method = st.radio("Application method:",
                               ["📋 Manual (I'll submit on the job site)",
                                "📧 Email application via Gmail"],
                               horizontal=True)

            if "Manual" in method:
                st.info(f"Open the job posting and apply manually: [{job.get('url','')}]({job.get('url','')})")
                c1, c2, c3 = st.columns(3)
                with c1: confirm1 = st.checkbox("Reviewed the resume")
                with c2: confirm2 = st.checkbox("Reviewed the cover letter")
                with c3: confirm3 = st.checkbox("Application submitted on job site")

                if st.button("✅ Mark as Applied", type="primary",
                              disabled=not (confirm1 and confirm2 and confirm3)):
                    from modules.database import insert_application
                    insert_application({
                        "job_id": job_id, "resume_path": resume_path,
                        "cover_letter_path": cl_path, "jd_path": "",
                        "ai_summary": "", "tailoring_notes": "",
                        "applied_at": datetime.now().isoformat(),
                        "application_method": "manual",
                        "confirmation_number": "", "gmail_thread_id": ""
                    })
                    update_job_status(job_id, "applied", "Marked as applied manually")
                    st.success("✅ Marked as applied!")

            else:
                email_to      = st.text_input("Recruiter/HR email:")
                email_subject = st.text_input("Subject:",
                    value=f"Application for {job['title']} — {YOUR_NAME}")
                email_body    = st.text_area("Email body:", height=150,
                    value=f"Dear Hiring Manager,\n\nPlease find my application for the "
                          f"{job['title']} role attached.\n\nBest regards,\n{YOUR_NAME}")

                if st.button("📤 Send via Gmail", type="primary"):
                    if not email_to:
                        st.error("Enter recipient email.")
                    else:
                        try:
                            from modules.gmail_tracker import get_gmail_service
                            from email.mime.multipart import MIMEMultipart
                            from email.mime.base import MIMEBase
                            from email import encoders
                            import base64

                            service = get_gmail_service()
                            msg = MIMEMultipart()
                            msg["To"] = email_to
                            msg["Subject"] = email_subject
                            from email.mime.text import MIMEText
                            msg.attach(MIMEText(email_body, "plain"))

                            for fpath in [resume_path, cl_path]:
                                if fpath and Path(fpath).exists():
                                    part = MIMEBase("application","octet-stream")
                                    part.set_payload(Path(fpath).read_bytes())
                                    encoders.encode_base64(part)
                                    part.add_header("Content-Disposition",
                                                    f"attachment; filename={Path(fpath).name}")
                                    msg.attach(part)

                            raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
                            service.users().messages().send(
                                userId="me", body={"raw": raw}).execute()
                            update_job_status(job_id, "applied", f"Email sent to {email_to}")
                            st.success(f"✅ Email sent to {email_to}!")
                        except Exception as e:
                            st.error(f"Email error: {e}")


# ═══════════════════════════════════════════════════════════════════════════
# GMAIL TRACKER
# ═══════════════════════════════════════════════════════════════════════════
elif page == "📧 Gmail Tracker":
    st.title("📧 Gmail Application Tracker")
    from modules.gmail_tracker import is_gmail_connected, scan_inbox_for_updates

    if not is_gmail_connected():
        st.warning("Gmail not connected.", icon="⚠️")
        st.markdown("""
**Setup in 3 steps:**
1. Go to [Google Cloud Console](https://console.cloud.google.com/) → Create project
2. Enable **Gmail API** → Create **OAuth 2.0 credentials** → Download as `credentials.json`
3. Save to `credentials/gmail_credentials.json` then click **Connect Gmail**
        """)
        if st.button("🔗 Connect Gmail", type="primary"):
            with st.spinner("Opening browser for authorization..."):
                try:
                    from modules.gmail_tracker import get_gmail_service
                    get_gmail_service()
                    st.success("✅ Gmail connected!")
                    st.rerun()
                except Exception as e:
                    st.error(f"Connection failed: {e}")
    else:
        st.success("✅ Gmail connected")
        if st.button("🔄 Scan Inbox for Updates", type="primary", use_container_width=True):
            with st.spinner("Scanning..."):
                try:
                    updates = scan_inbox_for_updates()
                    if updates:
                        st.success(f"Found {len(updates)} status updates!")
                        for u in updates:
                            st.markdown(
                                f"📬 **{u['title']}** @ {u['company']}: "
                                f"`{u['old_status']}` → `{u['new_status']}`  \n"
                                f"_{u['email_subject']}_"
                            )
                    else:
                        st.info("No new updates found.")
                except Exception as e:
                    st.error(f"Scan error: {e}")

        st.divider()
        st.subheader("Application Status Board")
        applied = get_jobs(status="applied") + get_jobs(status="interview")
        for job in applied:
            emoji = {"applied":"📤","interview":"🎤","offer":"🎉","rejected":"❌"}.get(job["status"],"📋")
            st.markdown(
                f"{emoji} **{job['title']}** @ {job['company']} — "
                f"`{job['status'].upper()}`  |  {str(job.get('date_found',''))[:10]}"
            )


# ═══════════════════════════════════════════════════════════════════════════
# SETTINGS
# ═══════════════════════════════════════════════════════════════════════════
elif page == "⚙️ Settings":
    st.title("⚙️ Settings")
    tab1, tab2, tab3, tab4 = st.tabs(["🔑 Apify", "⏰ Scheduler", "🤖 AI Model", "📁 Files"])

    # ── Apify Tab ──
    with tab1:
        st.markdown("### Apify API Token")
        st.markdown(
            "Apify runs your scrapers in the cloud — no browser, no logins, no PC required.  \n"
            "**Free tier** gives $5/month credits — more than enough for daily job searches."
        )
        st.markdown("""
**Get your free token:**
1. Go to **[apify.com](https://apify.com)** and sign up (free)
2. Click your avatar → **Settings** → **Integrations**
3. Copy the **Personal API token**
4. Paste it in `config.py` → `APIFY_API_TOKEN = "your_token_here"`
5. Restart the app (`Ctrl+C` then `streamlit run app.py`)
        """)
        if APIFY_API_TOKEN:
            st.success(f"✅ Token set: `{APIFY_API_TOKEN[:8]}...{APIFY_API_TOKEN[-4:]}`")
            if st.button("🧪 Test Apify Connection"):
                with st.spinner("Testing..."):
                    try:
                        from apify_client import ApifyClient
                        client = ApifyClient(APIFY_API_TOKEN)
                        me = client.user("me").get()
                        st.success(f"✅ Connected as: {me.get('username','?')}  "
                                   f"| Plan: {me.get('plan',{}).get('tier','?')}  "
                                   f"| Credits: ${me.get('plan',{}).get('monthlyUsage',{}).get('usdAmount','?')}")
                    except Exception as e:
                        st.error(f"Connection failed: {e}")
        else:
            st.error("❌ Token not set. Edit `config.py` and restart.")

    # ── Scheduler Tab ──
    with tab2:
        st.markdown("### Daily Auto-Scrape at 12:00 AM")
        st.info(
            "This sets up a **cron schedule on Apify's servers** that runs every day at "
            "**12:00 AM US Eastern** — even when your PC is off. Results sync automatically "
            "next time you open the app.",
            icon="⏰"
        )
        st.markdown(f"**Current schedule:** `{APIFY_SCHEDULE_CRON}` (05:00 UTC = 12:00 AM EST)")
        st.markdown(
            "To change the time, edit `APIFY_SCHEDULE_CRON` in `config.py`.  \n"
            "Format: `minute hour * * *` — e.g. `0 5 * * *` = 05:00 UTC daily"
        )
        st.divider()

        if not APIFY_API_TOKEN:
            st.error("Set your Apify token first (Apify tab above).")
        else:
            col1, col2 = st.columns(2)
            with col1:
                if st.button("⏰ Create / Update Daily Schedule", type="primary",
                              use_container_width=True):
                    log = st.empty()
                    lines = []
                    def cb(msg):
                        lines.append(msg)
                        log.code("\n".join(lines))
                    with st.spinner("Setting up schedules on Apify..."):
                        try:
                            from modules.scheduler import setup_all_schedules
                            result = setup_all_schedules(status_cb=cb)
                            st.success(
                                f"✅ Schedules created for: {', '.join(result.keys())}  \n"
                                f"Jobs will be scraped daily at **12:00 AM US Eastern** "
                                f"automatically."
                            )
                        except Exception as e:
                            st.error(f"Failed: {e}")

            with col2:
                if st.button("📊 View Current Schedules", use_container_width=True):
                    try:
                        from modules.scheduler import get_schedule_status
                        schedules = get_schedule_status()
                        if schedules:
                            for s in schedules:
                                st.markdown(
                                    f"**{s['board'].capitalize()}** — "
                                    f"{'✅ Active' if s['is_enabled'] else '⏸️ Paused'}  \n"
                                    f"Next run: `{s['next_run'][:16]}` UTC"
                                )
                        else:
                            st.info("No schedules found. Click 'Create Schedule' first.")
                    except Exception as e:
                        st.error(f"Error: {e}")

    # ── AI Tab ──
    with tab3:
        st.markdown("### AI Provider")
        st.code("""
# In config.py:
AI_PROVIDER = "ollama"      # Free, local — RECOMMENDED
AI_PROVIDER = "gemini"      # Free API tier (needs GEMINI_API_KEY)
AI_PROVIDER = "anthropic"   # Paid (needs ANTHROPIC_API_KEY)
OLLAMA_MODEL = "llama3.2"
        """)
        if st.button("🧪 Test AI"):
            with st.spinner("Testing..."):
                try:
                    result = call_llm("Say 'Hello, I am working!' in exactly 5 words.")
                    st.success(f"✅ {result[:100]}")
                except Exception as e:
                    st.error(f"❌ {e}")

    # ── Files Tab ──
    with tab4:
        st.markdown(f"**Master Resume:** `{MASTER_RESUME}`")
        st.markdown(f"**Applications:** `{APPLICATIONS}`")
        new_resume = st.file_uploader("Replace master resume (.docx)", type="docx")
        if new_resume and st.button("Replace Master Resume"):
            MASTER_RESUME.write_bytes(new_resume.read())
            st.success("✅ Updated!")
