"""
modules/resume_generator.py — Generates tailored DOCX resume and cover letter
"""

import re
import shutil
from datetime import datetime
from pathlib import Path

from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from config import (MASTER_RESUME, APPLICATIONS, YOUR_NAME, YOUR_EMAIL,
                    YOUR_PHONE, YOUR_LOCATION, YOUR_LINKEDIN, YOUR_GITHUB)

BLUE  = RGBColor(0x1F, 0x4E, 0x79)
LBLUE = RGBColor(0x2E, 0x75, 0xB6)
GRAY  = RGBColor(0x59, 0x59, 0x59)


def _safe_name(text: str) -> str:
    return re.sub(r'[^\w\-]', '_', text)[:40]


def _make_output_dir(company: str, job_title: str) -> Path:
    ts    = datetime.now().strftime("%Y%m%d_%H%M%S")
    name  = f"{ts}_{_safe_name(company)}_{_safe_name(job_title)}"
    d     = APPLICATIONS / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def _set_font(run, size_pt: int, bold=False, color=None, italic=False):
    run.font.size    = Pt(size_pt)
    run.font.bold    = bold
    run.font.italic  = italic
    run.font.name    = "Arial"
    if color:
        run.font.color.rgb = color


def _add_hr(doc, color_hex="2E75B6"):
    """Add a horizontal rule as a paragraph border."""
    p   = doc.add_paragraph()
    pPr = p._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), color_hex)
    pBdr.append(bottom)
    pPr.append(pBdr)
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after  = Pt(2)
    return p


def _section_header(doc, title: str):
    _add_hr(doc)
    p = doc.add_paragraph()
    run = p.add_run(title.upper())
    _set_font(run, 11, bold=True, color=BLUE)
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after  = Pt(2)
    return p


def _job_header(doc, title, company, location, dates):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after  = Pt(1)

    r1 = p.add_run(title)
    _set_font(r1, 11, bold=True)

    r2 = p.add_run("  |  ")
    _set_font(r2, 10, color=GRAY)

    r3 = p.add_run(company)
    _set_font(r3, 11, bold=True, color=LBLUE)

    r4 = p.add_run(f"  |  {location}")
    _set_font(r4, 10, color=GRAY)

    # Right-align dates via tab
    p.add_run("\t")
    r5 = p.add_run(dates)
    _set_font(r5, 10, color=GRAY, italic=True)
    p.paragraph_format.tab_stops.add_tab_stop(Inches(6.5))
    return p


def _bullet(doc, text: str, bold_prefix: str = ""):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after  = Pt(1)
    p.paragraph_format.left_indent  = Inches(0.25)
    if bold_prefix:
        r1 = p.add_run(bold_prefix)
        _set_font(r1, 10, bold=True)
    r2 = p.add_run(text)
    _set_font(r2, 10)
    return p


def generate_tailored_resume(
    tailoring_data: dict,
    job_title: str,
    company: str,
    job_id: str
) -> Path:
    """
    Creates a tailored DOCX resume based on the master resume
    with AI-driven ordering and emphasis.
    Returns path to the saved DOCX.
    """
    APPLICATIONS.mkdir(parents=True, exist_ok=True)
    out_dir = _make_output_dir(company, job_title)

    # Load master resume as template
    master = Document(str(MASTER_RESUME))

    # Build new tailored doc
    doc = Document()

    # Page margins (0.75 inch all around for more content)
    for section in doc.sections:
        section.top_margin    = Inches(0.75)
        section.bottom_margin = Inches(0.75)
        section.left_margin   = Inches(0.75)
        section.right_margin  = Inches(0.75)

    # ── Header ──
    name_p = doc.add_paragraph()
    name_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    name_run = name_p.add_run(YOUR_NAME)
    _set_font(name_run, 22, bold=True, color=BLUE)
    name_p.paragraph_format.space_after = Pt(2)

    contact_p = doc.add_paragraph()
    contact_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    contact_text = f"{YOUR_LOCATION}  |  {YOUR_PHONE}  |  {YOUR_EMAIL}  |  LinkedIn  |  GitHub"
    cr = contact_p.add_run(contact_text)
    _set_font(cr, 9, color=GRAY)
    contact_p.paragraph_format.space_after = Pt(6)

    # ── Summary ──
    _section_header(doc, "Professional Summary")
    summary_text = tailoring_data.get("summary", "")
    if summary_text:
        sp = doc.add_paragraph()
        sr = sp.add_run(summary_text)
        _set_font(sr, 10)
        sp.paragraph_format.space_after = Pt(4)

    # ── Skills (reordered by AI) ──
    _section_header(doc, "Technical Skills")

    # Extract skills from master resume
    skill_map = _extract_skills_from_master(master)
    ordered   = tailoring_data.get("skills_order", list(skill_map.keys()))

    for category in ordered:
        if category in skill_map:
            sp = doc.add_paragraph()
            sp.paragraph_format.space_before = Pt(2)
            sp.paragraph_format.space_after  = Pt(2)
            label_r = sp.add_run(f"{category}: ")
            _set_font(label_r, 10, bold=True, color=BLUE)
            val_r = sp.add_run(skill_map[category])
            _set_font(val_r, 10)

    # ── Experience ──
    _section_header(doc, "Professional Experience")

    exp_highlights = {e["role"]: e for e in tailoring_data.get("experience_highlights", [])}
    experience_data = _extract_experience_from_master(master)

    for role in experience_data:
        _job_header(doc, role["title"], role["company"], role["location"], role["dates"])
        bullets = role["bullets"]

        # Reorder: AI-highlighted bullets first
        highlight = exp_highlights.get(f"{role['title']} at {role['company']}", {})
        top = highlight.get("bullets_to_emphasize", [])
        top_bullets    = [b for b in bullets if any(t[:30] in b for t in top)]
        other_bullets  = [b for b in bullets if b not in top_bullets]
        ordered_bullets = top_bullets + other_bullets

        for b in ordered_bullets[:6]:  # Max 6 bullets per role
            _bullet(doc, b)

    # ── Education ──
    _section_header(doc, "Education")
    _job_header(doc, "M.S., Computer Science",
                "University of North Carolina at Charlotte", "Charlotte, NC", "Aug 2024 – Present")
    _bullet(doc, "GPA: 3.88/4.0  |  Graduate Research Assistant  |  Focus: AI trustworthiness, distributed systems, ML")

    _job_header(doc, "B.Tech, Computer Science Engineering",
                "CMR Technical Campus", "Hyderabad, India", "Aug 2018 – Jul 2022")
    _bullet(doc, "GPA: 7.24/10.0")

    # ── Projects (AI-ordered) ──
    _section_header(doc, "Projects")
    all_projects   = _extract_projects_from_master(master)
    featured_order = tailoring_data.get("projects_to_feature", [p["name"] for p in all_projects])

    def proj_sort_key(p):
        name = p["name"]
        for i, f in enumerate(featured_order):
            if f.lower() in name.lower() or name.lower() in f.lower():
                return i
        return len(featured_order)

    sorted_projects = sorted(all_projects, key=proj_sort_key)

    for proj in sorted_projects[:5]:  # Top 5 projects
        ph = doc.add_paragraph()
        ph.paragraph_format.space_before = Pt(6)
        ph.paragraph_format.space_after  = Pt(1)
        pr = ph.add_run(proj["name"])
        _set_font(pr, 11, bold=True, color=BLUE)
        if proj.get("dates"):
            ph.add_run("\t")
            dr = ph.add_run(proj["dates"])
            _set_font(dr, 10, color=GRAY, italic=True)
            ph.paragraph_format.tab_stops.add_tab_stop(Inches(6.5))
        for b in proj["bullets"][:4]:
            _bullet(doc, b)

    # ── Certifications ──
    _section_header(doc, "Certifications")
    for cert in ["AWS Academy Data Engineering", "Deep Learning Online Certification",
                 "SQL Certification", "Blockchain and Its Applications",
                 "Introduction to Research"]:
        _bullet(doc, cert)

    out_path = out_dir / f"{_safe_name(YOUR_NAME)}_Resume_{_safe_name(company)}.docx"
    doc.save(str(out_path))
    return out_path


def generate_cover_letter_docx(cover_letter_text: str,
                                job_title: str, company: str,
                                job_id: str,
                                out_dir: Path = None) -> Path:
    """Saves cover letter text as a formatted DOCX."""
    if out_dir is None:
        APPLICATIONS.mkdir(parents=True, exist_ok=True)
        out_dir = _make_output_dir(company, job_title)

    doc = Document()
    for section in doc.sections:
        section.top_margin    = Inches(1)
        section.bottom_margin = Inches(1)
        section.left_margin   = Inches(1)
        section.right_margin  = Inches(1)

    # Header
    hp = doc.add_paragraph()
    hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _set_font(hp.add_run(YOUR_NAME), 16, bold=True, color=BLUE)

    cp = doc.add_paragraph()
    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _set_font(cp.add_run(
        f"{YOUR_EMAIL}  |  {YOUR_PHONE}  |  {YOUR_LOCATION}"
    ), 10, color=GRAY)

    doc.add_paragraph()

    # Date
    dp = doc.add_paragraph()
    _set_font(dp.add_run(datetime.now().strftime("%B %d, %Y")), 10)

    doc.add_paragraph()

    # Salutation
    sp = doc.add_paragraph()
    _set_font(sp.add_run(f"Hiring Manager\n{company}"), 10)

    doc.add_paragraph()
    sub = doc.add_paragraph()
    _set_font(sub.add_run(f"Re: {job_title} Position"), 10, bold=True)
    doc.add_paragraph()

    # Body paragraphs
    for para in cover_letter_text.split("\n\n"):
        para = para.strip()
        if para:
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(8)
            _set_font(p.add_run(para), 10.5)

    # Closing
    doc.add_paragraph()
    for line in ["Sincerely,", "", YOUR_NAME]:
        cp2 = doc.add_paragraph()
        _set_font(cp2.add_run(line), 10.5)

    out_path = out_dir / f"{_safe_name(YOUR_NAME)}_CoverLetter_{_safe_name(company)}.docx"
    doc.save(str(out_path))
    return out_path


# ── Master Resume Extractors ────────────────────────────────────────────────

def _extract_skills_from_master(doc: Document) -> dict:
    skill_map = {}
    current_label = None
    in_skills = False

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        if "TECHNICAL SKILLS" in text.upper():
            in_skills = True
            continue
        if in_skills and any(h in text.upper() for h in
                             ["PROFESSIONAL EXPERIENCE", "EDUCATION", "PROJECTS"]):
            break
        if in_skills and ":" in text:
            parts = text.split(":", 1)
            label = parts[0].strip()
            value = parts[1].strip() if len(parts) > 1 else ""
            # Strip bold markers if any
            label = re.sub(r'\*+', '', label).strip()
            if label:
                skill_map[label] = value
    return skill_map


def _extract_experience_from_master(doc: Document) -> list:
    """Returns list of dicts: {title, company, location, dates, bullets}"""
    roles = []
    in_exp = False
    current_role = None

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        if "PROFESSIONAL EXPERIENCE" in text.upper():
            in_exp = True
            continue
        if in_exp and "EDUCATION" in text.upper():
            if current_role:
                roles.append(current_role)
            break
        if not in_exp:
            continue

        # Detect role header by checking for "|" separator pattern
        if " | " in text and not text.startswith("•") and not text.startswith("-"):
            if current_role:
                roles.append(current_role)
            parts = [p.strip() for p in text.split("|")]
            title    = parts[0] if len(parts) > 0 else text
            company  = parts[1] if len(parts) > 1 else ""
            location = parts[2] if len(parts) > 2 else ""
            dates    = parts[3] if len(parts) > 3 else ""
            # Remove tab-separated date if in same string
            if "\t" in title:
                title_parts = title.split("\t")
                title = title_parts[0].strip()
            current_role = {"title": title, "company": company,
                            "location": location, "dates": dates, "bullets": []}
        elif current_role and (text.startswith("•") or text.startswith("-")
                               or para.style.name == "List Bullet"):
            current_role["bullets"].append(text.lstrip("•-").strip())

    if current_role:
        roles.append(current_role)
    return roles


def _extract_projects_from_master(doc: Document) -> list:
    projects = []
    in_proj  = False
    current  = None

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        if "PROJECTS" in text.upper():
            in_proj = True
            continue
        if in_proj and "CERTIFICATION" in text.upper():
            if current:
                projects.append(current)
            break
        if not in_proj:
            continue

        is_bullet = (text.startswith("•") or text.startswith("-")
                     or para.style.name == "List Bullet")
        if not is_bullet and current and len(text) > 5:
            # New project header
            projects.append(current)
            name  = text.split("---")[0].split("|")[0].split("\t")[0].strip()
            dates = ""
            if "\t" in text:
                dates = text.split("\t")[-1].strip()
            current = {"name": name, "dates": dates, "bullets": []}
        elif not is_bullet and not current and len(text) > 5:
            name  = text.split("---")[0].split("|")[0].split("\t")[0].strip()
            dates = text.split("\t")[-1].strip() if "\t" in text else ""
            current = {"name": name, "dates": dates, "bullets": []}
        elif is_bullet and current:
            current["bullets"].append(text.lstrip("•-").strip())

    if current:
        projects.append(current)
    return projects
