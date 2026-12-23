# JobPilot

A free, self-hostable, multi-user job-search assistant. Upload your resume once, set your preferences, and JobPilot finds matching jobs, tailors your resume to each one with a free LLM, queues applications, tracks everything in a CSV database, and notifies you. A small local agent on your computer lets dashboard buttons run the browser automation (apply, Naukri refresh).

## Architecture

```
 Render free web service                          Your computer
 ┌────────────────────────────────┐   HTTPS      ┌─────────────────────────────┐
 │ Flask dashboard + User manual  │◄────────────►│ agent.py (127.0.0.1:8765)   │
 │ Job search: Remotive, Adzuna,  │  token auth  │   ▲ called by dashboard     │
 │   Greenhouse + Lever boards    │              │   │ buttons in your browser │
 │ LLM resume tailoring           │              │ local_worker.py (Playwright)│
 │ CSV database per user          │              │  • apply to queued jobs      │
 │ Telegram / email alerts        │              │  • refresh Naukri profile   │
 │ Scheduler + keep-alive ping    │              │  • discover Naukri jobs     │
 └──────────────┬─────────────────┘              └─────────────────────────────┘
                └──► optional mirror to Google Drive
```

Why two parts: Render's free tier has limited memory, no persistent disk, and its datacenter IPs are blocked by Naukri and Indeed. The browser work therefore runs on your own computer, where you are logged in.

## Everything is free

| Part | Free option used | Catch |
|---|---|---|
| Hosting | Render free web service | 750 hrs/month, sleeps after 15 min idle, disk wiped on restart |
| Code | GitHub (private repos are free) | none |
| Persistent data | Google Drive (15 GB) via Google Cloud OAuth | one-time setup |
| AI model | **Groq free tier** (default), Google Gemini, OpenRouter free models, or local Ollama. xAI Grok is credits-based, not free | rate limits |
| Jobs | Remotive, Greenhouse, Lever public APIs; Adzuna free key | fair-use limits |
| Alerts | Telegram bot, Gmail SMTP | none |
| Keep awake | Self-ping + a free uptime monitor (UptimeRobot or cron-job.org) | check their current free limits |
| Browser automation | Playwright (open source) | runs on your PC |

Anthropic, OpenAI and xAI Grok are supported but are **paid or credit-based**, so they are not the default.

## Features

- **Autopilot:** searches, tailors resumes and applies on a schedule with no clicking, with safety rules (match threshold, daily cap, skip on CAPTCHA/unanswered questions, confirm-before-Applied)
- GitHub-style UI: Dashboard, Jobs, Job Search, Resume & Profile, Autopilot, Settings, Help; in-place pop-up messages; setup checklist
- Multi-user: separate data per user, invite-only sign-up, hashed passwords, CSRF protection, login throttling, encrypted API keys
- Per-job tailored resume and cover note. The prompt forbids inventing experience.
- **Your own LaTeX resume template:** your preamble is kept, only the content is tailored, and a PDF plus `.tex` are produced (compile errors are auto-repaired once; unsafe LaTeX is rejected)
- **Forgot password** by email (or Telegram), single-use 1-hour links, change-password, admin reset links
- Sources: Remotive, RemoteOK, Adzuna, Greenhouse, Lever, Ashby, Workable, plus Naukri and Indeed through the local agent
- Browser worker either as a **local agent** on your PC, or **on the server itself** via `jobpilot.config.json` (`worker_mode: server`, Docker deployment, cookie-based Naukri login)
- Dashboard buttons or fully automatic; live log; in-browser Submit/Skip banners (local); diagnostics
- Optional GitHub Actions workflow applies to career pages while your PC is off
- Clear error messages for the AI model and Telegram, with one-click tests and Telegram chat-ID detection
- Storage: local disk or Google Drive mirror

## Quick start (local test)

```bash
pip install -r requirements.txt
export SECRET_KEY=$(python -c "import secrets;print(secrets.token_urlsafe(48))")   # PowerShell: see INSTALL.md
python app.py        # http://localhost:5000, first account becomes admin
```

Full deployment: **[INSTALL.md](INSTALL.md)**. Operating manual: **[USER_GUIDE.md](USER_GUIDE.md)**.

## Honest limitations

- Naukri and Indeed have no public API, and their terms restrict automation. Automated applying and refreshing can get an account flagged. Use sparingly, at your own risk.
- Third-party page layouts change; worker selectors may need updating.
- Forms with CAPTCHAs, login walls or custom questions can't be completed automatically; Autopilot skips them and tells you.
- Autopilot needs the local agent on a computer that stays on (except the optional career-page workflow). Indeed and LinkedIn applications are not automated.
- Free LLM tiers have daily and per-minute limits and some may use your prompts to improve their products. Your resume is personal data; read each provider's terms.
- The server worker needs a Docker deployment and enough RAM (Render's free 512 MB can run out when Chromium starts); Naukri/Indeed often block datacenter addresses.
- LaTeX: pdflatex-style single-file templates only; templates using file-access commands are rejected for security.
- CSV storage suits individuals and small groups.

## Layout

```
app.py              Flask app, routes, scheduler
core/               store (CSV, crypto, Drive) · jobs · llm · resume · pipeline · notify
templates/ static/  GitHub-style UI
worker/             agent.py · local_worker.py · config.py · start_agent.bat/.sh
.github/workflows/  optional cloud career-page applying
scripts/            Google Drive token helper
render.yaml         Render blueprint (light, no browser/LaTeX)
render.docker.yaml  Render blueprint with LaTeX + Chromium
Dockerfile          image for the above
jobpilot.config.json  worker_mode and other server settings
```

License: MIT.
