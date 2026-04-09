"""
modules/ai_tailor.py — AI engine for resume tailoring and cover letter generation
Supports: Ollama (local/free), Google Gemini (free tier), Anthropic (paid)
"""

import json
import logging
import re
from pathlib import Path


def _repair_and_parse_json(raw: str) -> dict:
    """
    Robustly parse JSON from LLM output.
    Handles: markdown fences, trailing commas, single quotes,
    unescaped newlines inside strings, and extra text around the JSON.
    """
    # 1. Strip markdown code fences  ```json ... ``` or ``` ... ```
    raw = re.sub(r"```(?:json)?\s*", "", raw).strip()

    # 2. Extract the outermost { ... } block
    start = raw.find("{")
    end   = raw.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"No JSON object found in LLM response:\n{raw[:400]}")
    raw = raw[start:end+1]

    # 3. Remove trailing commas before } or ]  (invalid JSON but common LLM output)
    raw = re.sub(r",\s*([}\]])", r"", raw)

    # 4. Replace literal newlines/tabs inside string values with escaped versions
    #    (Handles cases where LLM puts a real newline inside a JSON string value)
    def fix_newlines_in_strings(s):
        result   = []
        in_str   = False
        escape   = False
        for ch in s:
            if escape:
                result.append(ch)
                escape = False
            elif ch == "\\":
                result.append(ch)
                escape = True
            elif ch == '"' and not escape:
                in_str = not in_str
                result.append(ch)
            elif in_str and ch == "\n":
                result.append("\\n")
            elif in_str and ch == "\t":
                result.append("\\t")
            elif in_str and ch == "\r":
                result.append("")   # strip carriage returns
            else:
                result.append(ch)
        return "".join(result)

    raw = fix_newlines_in_strings(raw)

    # 5. Try parsing — if still failing, attempt multiple recovery strategies
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        # Strategy A: truncate to error position and close all open brackets
        truncated = raw[:e.pos].rstrip().rstrip(",")

        # Count unclosed brackets and close them in reverse order
        opens  = []
        in_str = False
        esc    = False
        for ch in truncated:
            if esc:
                esc = False
                continue
            if ch == "\\": esc = True; continue
            if ch == '"' and not esc: in_str = not in_str; continue
            if not in_str:
                if ch in "{[": opens.append("}" if ch == "{" else "]")
                elif ch in "}]" and opens: opens.pop()

        closing = "".join(reversed(opens))
        candidate = truncated + closing

        try:
            return json.loads(candidate)
        except Exception:
            pass

        # Strategy B: extract only the fields we can parse individually
        result = {}
        for field in ["summary", "match_score", "tailoring_notes"]:
            m = re.search(rf'"{field}"\s*:\s*(".*?"|\d+)', raw, re.DOTALL)
            if m:
                try:
                    result[field] = json.loads(m.group(1))
                except Exception:
                    result[field] = m.group(1).strip('"')

        # Fill safe defaults for list fields
        result.setdefault("summary", "Tailored summary could not be generated — please edit manually.")
        result.setdefault("skills_order", ["Languages", "ML & Data Science", "Data Engineering",
                                            "Cloud & DevOps", "Frameworks & Databases", "Tools"])
        result.setdefault("projects_to_feature", ["Manhua Matchmaker", "SafeCity-ML",
                                                    "AWS Serverless Data Pipeline",
                                                    "Customer Churn MLOps Pipeline"])
        result.setdefault("experience_highlights", [])
        result.setdefault("keywords_added", [])
        result.setdefault("match_score", 70)
        result.setdefault("tailoring_notes", "Partial tailoring applied — JSON was truncated by model.")

        if "summary" in result:
            return result   # Partial recovery — better than crashing

        raise ValueError(
            f"Could not parse JSON from LLM response.\n"
            f"Parse error: {e}\n"
            f"Raw (first 500 chars):\n{raw[:500]}"
        )

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import (AI_PROVIDER, OLLAMA_MODEL, OLLAMA_BASE_URL,
                    GEMINI_API_KEY, ANTHROPIC_API_KEY, YOUR_NAME,
                    YOUR_EMAIL, YOUR_PHONE, YOUR_LOCATION,
                    YOUR_LINKEDIN, YOUR_GITHUB)

logger = logging.getLogger(__name__)

# ── LLM Caller ────────────────────────────────────────────────────────────

def call_llm(prompt: str, system: str = "") -> str:
    """Send prompt to configured AI provider, return text response."""

    if AI_PROVIDER == "ollama":
        return _call_ollama(prompt, system)
    elif AI_PROVIDER == "gemini":
        return _call_gemini(prompt, system)
    elif AI_PROVIDER == "anthropic":
        return _call_anthropic(prompt, system)
    else:
        raise ValueError(f"Unknown AI_PROVIDER: {AI_PROVIDER}")


def _call_ollama(prompt: str, system: str) -> str:
    import requests
    payload = {
        "model"  : OLLAMA_MODEL,
        "prompt" : f"{system}\n\n{prompt}" if system else prompt,
        "stream" : False,
        "options": {"temperature": 0.3, "num_predict": 4096}
    }
    try:
        r = requests.post(f"{OLLAMA_BASE_URL}/api/generate", json=payload, timeout=120)
        r.raise_for_status()
        return r.json().get("response", "")
    except Exception as e:
        logger.error(f"Ollama error: {e}")
        raise RuntimeError(f"Ollama call failed: {e}. Is Ollama running? Run: ollama serve")


def _call_gemini(prompt: str, system: str) -> str:
    import requests
    if not GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY not set in config.py")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-pro:generateContent?key={GEMINI_API_KEY}"
    full = f"{system}\n\n{prompt}" if system else prompt
    payload = {"contents": [{"parts": [{"text": full}]}]}
    r = requests.post(url, json=payload, timeout=60)
    r.raise_for_status()
    return r.json()["candidates"][0]["content"]["parts"][0]["text"]


def _call_anthropic(prompt: str, system: str) -> str:
    import requests
    if not ANTHROPIC_API_KEY:
        raise ValueError("ANTHROPIC_API_KEY not set in config.py")
    headers = {
        "x-api-key"        : ANTHROPIC_API_KEY,
        "anthropic-version": "2023-06-01",
        "content-type"     : "application/json",
    }
    payload = {
        "model"     : "claude-sonnet-4-6",
        "max_tokens": 2048,
        "system"    : system,
        "messages"  : [{"role": "user", "content": prompt}],
    }
    r = requests.post("https://api.anthropic.com/v1/messages",
                      headers=headers, json=payload, timeout=60)
    r.raise_for_status()
    return r.json()["content"][0]["text"]


# ── Resume Tailoring ───────────────────────────────────────────────────────

def tailor_resume(master_resume_text: str, job_description: str,
                  job_title: str, company: str) -> dict:
    """
    Returns a dict with:
      - summary: tailored professional summary (1 paragraph)
      - skills: reordered / filtered skills section
      - experience_highlights: list of bullet changes per role
      - projects_to_feature: ordered list of project names (most to least relevant)
      - keywords_added: list of JD keywords woven in
      - match_score: estimated ATS match 0-100
      - tailoring_notes: brief explanation of changes
    """

    system = """You are an expert ATS-optimized resume writer for software engineering and data science roles.
Your job is to tailor a candidate's master resume to a specific job description.
You must:
1. Preserve ALL truthful information — never fabricate experience or skills.
2. Reorder and emphasize what is most relevant to the JD.
3. Weave in exact keywords from the JD naturally.
4. Return ONLY valid JSON — no markdown, no explanation outside the JSON."""

    prompt = f"""
Job Title: {job_title}
Company: {company}

JOB DESCRIPTION (key parts):
{job_description[:2000]}

CANDIDATE RESUME (key parts):
{master_resume_text[:2000]}

Return ONLY a JSON object with these exact keys. Keep all string values SHORT (1-2 sentences max).
No extra text before or after the JSON.
{{
  "summary": "2-3 sentence tailored summary. Be concise.",
  "skills_order": ["Category1", "Category2", "Category3", "Category4", "Category5", "Category6"],
  "projects_to_feature": ["Project1", "Project2", "Project3", "Project4"],
  "experience_highlights": [
    {{
      "role": "Title at Company",
      "bullets_to_emphasize": ["One key bullet"],
      "keywords_to_add": ["kw1", "kw2"]
    }}
  ],
  "keywords_added": ["kw1", "kw2", "kw3", "kw4", "kw5"],
  "match_score": 80,
  "tailoring_notes": "One sentence summary of changes."
}}
"""
    raw = call_llm(prompt, system)
    return _repair_and_parse_json(raw)


# ── Cover Letter Generation ────────────────────────────────────────────────

def generate_cover_letter(master_resume_text: str, job_description: str,
                           job_title: str, company: str,
                           tailoring_data: dict = None) -> str:
    """
    Returns a professional cover letter as plain text (3-4 paragraphs).
    """
    highlights = ""
    if tailoring_data:
        proj = ", ".join(tailoring_data.get("projects_to_feature", [])[:2])
        kw   = ", ".join(tailoring_data.get("keywords_added", [])[:6])
        highlights = f"\nKey projects to reference: {proj}\nKeywords to emphasize: {kw}"

    system = """You are an expert cover letter writer for software engineering and data science roles.
Write compelling, specific, non-generic cover letters that:
- Open with a strong hook (not 'I am writing to apply for...')
- Reference specific technologies from the JD
- Connect the candidate's actual experience to the role's needs
- Are 3-4 paragraphs, professional but not stiff
- End with a confident call to action
Return ONLY the cover letter text — no subject line, no formatting markup."""

    prompt = f"""
Candidate: {YOUR_NAME}
Email: {YOUR_EMAIL} | Phone: {YOUR_PHONE} | Location: {YOUR_LOCATION}
LinkedIn: {YOUR_LINKEDIN} | GitHub: {YOUR_GITHUB}

Applying for: {job_title} at {company}

=== JOB DESCRIPTION ===
{job_description[:3000]}

=== CANDIDATE RESUME SUMMARY ===
{master_resume_text[:2500]}
{highlights}

Write a 3-4 paragraph cover letter for this application.
"""
    return call_llm(prompt, system).strip()


# ── JD Analysis ───────────────────────────────────────────────────────────

def analyze_jd(job_description: str, job_title: str) -> dict:
    """Quick analysis of a JD — extract key requirements, nice-to-haves, red flags."""
    system = "You are a career coach analyzing job descriptions. Return only valid JSON."
    prompt = f"""
Analyze this job description for a {job_title} role.
Return JSON with:
{{
  "required_skills": ["skill1", "skill2", ...],
  "nice_to_have": ["skill1", ...],
  "experience_years": "0-2 or 2-4 etc.",
  "key_responsibilities": ["resp1", "resp2", ...],
  "red_flags": ["any concerns for entry-level candidate"],
  "apply_recommendation": "Strong Yes / Yes / Maybe / No",
  "reason": "1-2 sentence reason"
}}

Job Description:
{job_description[:3000]}
"""
    raw = call_llm(prompt, system)
    try:
        return _repair_and_parse_json(raw)
    except Exception:
        return {"apply_recommendation": "Maybe", "reason": "Could not parse JD analysis.",
                "required_skills": [], "nice_to_have": [], "red_flags": []}


# ── Master Resume Text Extractor ──────────────────────────────────────────

def extract_resume_text(docx_path: Path) -> str:
    """Extract plain text from master resume DOCX."""
    from docx import Document
    doc = Document(str(docx_path))
    lines = []
    for para in doc.paragraphs:
        text = para.text.strip()
        if text:
            lines.append(text)
    return "\n".join(lines)
