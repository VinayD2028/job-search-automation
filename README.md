# 🎯 Job Search Automation System

An end-to-end job search automation platform that scrapes job listings daily from LinkedIn and Indeed, uses a local LLM to tailor your resume and generate cover letters for each role, tracks applications via Gmail, and manages your entire pipeline through a local Streamlit web app.

---

## ✨ Features

- **Automated Job Scraping** — Scrapes LinkedIn and Indeed daily via Apify cloud actors. Runs at midnight automatically, no browser or login required. Filters by USA locations and entry-level experience out of the box.
- **AI Resume Tailoring** — Uses a local LLM (Ollama/llama3.2) to rewrite your professional summary, reorder skill sections, and surface the most relevant projects for each specific job description. Keywords from the JD are woven in naturally.
- **AI Cover Letter Generation** — Generates a tailored, non-generic cover letter per application using the same LLM.
- **Review UI** — Full Streamlit dashboard to review, edit, and approve tailored resumes and cover letters before applying.
- **Application Tracking** — SQLite database tracks every job across its full lifecycle: New → Reviewed → Tailored → Ready → Applied → Interview → Offer / Rejected.
- **Gmail Integration** — Scans your inbox daily for replies from companies and auto-updates job status (interview invite, rejection, offer) using keyword detection.
- **Job Board** — Filter, search, and sort all scraped jobs by match score, posted date, source, or status.

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    Streamlit Web App                     │
│  Dashboard │ Job Board │ AI Tailor │ Apply │ Gmail Track │
└────────────────────────┬────────────────────────────────┘
                         │
        ┌────────────────┼────────────────┐
        │                │                │
┌───────▼──────┐ ┌───────▼──────┐ ┌──────▼───────┐
│  Apify Cloud │ │  Ollama LLM  │ │  Gmail API   │
│  (Scraping)  │ │  (llama3.2)  │ │  (Tracking)  │
└───────┬──────┘ └───────┬──────┘ └──────┬───────┘
        │                │               │
        └────────────────▼───────────────┘
                  ┌──────────────┐
                  │  SQLite DB   │
                  │  + Local FS  │
                  └──────────────┘
```

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| UI | Streamlit |
| Job Scraping | Apify (worldunboxer/rapid-linkedin-scraper, george.the.developer/indeed-job-scraper) |
| AI / LLM | Ollama (llama3.2) — free, runs locally |
| Resume Generation | python-docx |
| Application Tracking | SQLite |
| Email Tracking | Gmail API (google-api-python-client) |
| Scheduling | Apify Cloud Schedules (cron) |
| Language | Python 3.12 |

---

## 📁 Project Structure

```
job_search_automation/
├── app.py                        # Main Streamlit app (7 pages)
├── config.example.py             # Config template — copy to config.py
├── requirements.txt
├── setup.bat                     # Windows one-click installer
├── run.bat                       # Windows one-click launcher
│
├── modules/
│   ├── scraper.py                # Apify-based job scraper
│   ├── ai_tailor.py              # LLM resume tailoring + cover letters
│   ├── resume_generator.py       # DOCX resume/cover letter generator
│   ├── database.py               # SQLite layer
│   ├── gmail_tracker.py          # Gmail API integration
│   ├── scheduler.py              # Apify cloud schedule management
│   └── apply_bot.py              # Application submission helpers
│
├── master_resume/                # Your master resume (not in repo)
├── storage/applications/         # Tailored resumes per job (not in repo)
├── credentials/                  # Gmail OAuth tokens (not in repo)
└── logs/                         # App logs (not in repo)
```

---

## 🚀 Getting Started

### Prerequisites
- Python 3.12 — [download](https://www.python.org/downloads/release/python-31210/)
- Ollama — [download](https://ollama.com/download) (free local LLM)
- Apify account — [sign up free](https://apify.com) (for job scraping)

### Installation

**1. Clone the repo:**
```bash
git clone https://github.com/VinayD2028/job-search-automation.git
cd job-search-automation
```

**2. Set up config:**
```bash
cp config.example.py config.py
# Edit config.py and fill in your details and API keys
```

**3. Run setup (Windows):**
```
Double-click setup.bat
```
This creates a Python 3.12 virtual environment and installs all dependencies.

**4. Add your master resume:**
```
Place your resume at: master_resume/master_resume.docx
```

**5. Pull the Ollama model:**
```bash
ollama pull llama3.2
```

**6. Launch the app:**
```
Double-click run.bat
```
App opens at `http://localhost:8501`

---

## ⚙️ Configuration

Copy `config.example.py` to `config.py` and fill in:

| Field | Description |
|---|---|
| `YOUR_NAME`, `YOUR_EMAIL` etc. | Your personal info for cover letters |
| `APIFY_API_TOKEN` | Free token from [apify.com](https://console.apify.com/account/integrations) |
| `JOB_TITLES` | List of roles you're targeting |
| `AI_PROVIDER` | `"ollama"` (free local) or `"gemini"` (free API) |
| `GMAIL_CREDENTIALS_FILE` | OAuth credentials from Google Cloud Console |

---

## 📸 App Screenshots

| Page | Description |
|---|---|
| 📊 Dashboard | Pipeline overview — jobs at each stage + activity timeline |
| 🔍 Search Jobs | Trigger Apify scrape or add jobs manually |
| 📋 Job Board | Browse, filter, and sort all jobs by score / posted date / status |
| 🤖 AI Tailor | One-click resume + cover letter tailoring with edit/preview |
| 📨 Applications | Manual apply or email via Gmail with attachments |
| 📧 Gmail Tracker | Scan inbox for interview/rejection/offer emails |
| ⚙️ Settings | Manage Apify token, AI model, and daily schedule |

---

## 🔒 Security Notes

- `config.py` is in `.gitignore` — your API keys never touch GitHub
- `credentials/` is in `.gitignore` — Gmail OAuth tokens stay local
- `master_resume/` is in `.gitignore` — your personal resume stays local
- `storage/` is in `.gitignore` — application documents stay local

---

## 🗺️ Roadmap

- [ ] PDF export for tailored resumes
- [ ] Gemini API support for cloud deployment
- [ ] Supabase integration for persistent cloud database
- [ ] Streamlit Cloud deployment
- [ ] More job boards (ZipRecruiter, Wellfound)
- [ ] Interview prep assistant (AI-generated Q&A from JD)

---

## 📄 License

MIT License — feel free to fork and adapt for your own job search.

---

*Built with Python, Streamlit, Apify, Ollama, and the Gmail API.*
