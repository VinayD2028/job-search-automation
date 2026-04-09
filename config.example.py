"""
config.example.py — Template configuration file
Copy this file to config.py and fill in your values.
NEVER commit config.py to GitHub — it contains your API keys.
"""

from pathlib import Path

# ── Paths ──────────────────────────────────────────────────────────────────
BASE_DIR        = Path(__file__).parent
MASTER_RESUME   = BASE_DIR / "master_resume" / "master_resume.docx"
STORAGE_DIR     = BASE_DIR / "storage"
APPLICATIONS    = STORAGE_DIR / "applications"
JOB_DESC_DIR    = STORAGE_DIR / "job_descriptions"
CREDENTIALS_DIR = BASE_DIR / "credentials"
DB_PATH         = STORAGE_DIR / "jobs.db"
LOG_PATH        = BASE_DIR / "logs" / "app.log"

# ── Your Info ──────────────────────────────────────────────────────────────
YOUR_NAME     = "Your Full Name"
YOUR_EMAIL    = "your.email@gmail.com"
YOUR_PHONE    = "+1 (555) 000-0000"
YOUR_LOCATION = "City, State"
YOUR_LINKEDIN = "https://www.linkedin.com/in/your-profile/"
YOUR_GITHUB   = "https://github.com/your-username"

# ── Job Search Preferences ─────────────────────────────────────────────────
JOB_TITLES = [
    "Data Engineer",
    "Data Scientist",
    "Machine Learning Engineer",
    "Software Engineer",
    "Full Stack Engineer",
    "Backend Engineer",
    "ML Engineer",
    "Data Analyst",
    "Cloud Data Engineer",
    "Python Developer",
]

LOCATIONS_USA = [
    "United States", "Remote", "New York, NY",
    "San Francisco, CA", "Seattle, WA", "Austin, TX",
    "Chicago, IL", "Boston, MA", "Charlotte, NC",
]

EXPERIENCE_LEVELS_WANTED = [
    "entry level", "entry-level", "associate", "junior",
    "0-1 years", "0-2 years", "1-2 years", "1-3 years",
    "new grad", "new graduate", "recent graduate",
]

SENIORITY_EXCLUDE_KEYWORDS = [
    "senior", "sr.", "sr ", "staff", "principal", "lead ",
    "manager", "director", "vp ", "vice president", "head of",
    "5+ years", "6+ years", "7+ years", "8+ years", "10+ years",
]

KEYWORDS_REQUIRED = [
    "Python", "SQL", "AWS", "Spark", "PySpark",
    "Machine Learning", "Data", "Cloud", "ETL", "API",
]

MIN_MATCH_SCORE    = 40
MAX_JOBS_PER_BOARD = 25

# ── Apify ──────────────────────────────────────────────────────────────────
# Get your free token at: https://console.apify.com/account/integrations
APIFY_API_TOKEN = ""   # <- paste your token here

APIFY_ACTORS = {
    "linkedin" : "worldunboxer/rapid-linkedin-scraper",
    "indeed"   : "george.the.developer/indeed-job-scraper",
}

JOB_BOARDS = {
    "linkedin" : True,
    "indeed"   : True,
}

# 05:00 UTC = 12:00 AM US Eastern
APIFY_SCHEDULE_CRON = "0 5 * * *"

# ── AI Model ───────────────────────────────────────────────────────────────
# Options: "ollama" (free local) | "gemini" (free API) | "anthropic" (paid)
AI_PROVIDER     = "ollama"
OLLAMA_MODEL    = "llama3.2"
OLLAMA_BASE_URL = "http://localhost:11434"
GEMINI_API_KEY  = ""       # get free key at: https://makersuite.google.com
ANTHROPIC_API_KEY = ""     # get key at: https://console.anthropic.com

# ── Gmail ──────────────────────────────────────────────────────────────────
GMAIL_CREDENTIALS_FILE = CREDENTIALS_DIR / "gmail_credentials.json"
GMAIL_TOKEN_FILE       = CREDENTIALS_DIR / "gmail_token.json"
GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.modify",
]
GMAIL_LABELS = {
    "applied"   : "Jobs/Applied",
    "interview" : "Jobs/Interview",
    "rejected"  : "Jobs/Rejected",
    "offer"     : "Jobs/Offer",
    "ghosted"   : "Jobs/Ghosted",
}

OUTPUT_FORMAT = "docx"
