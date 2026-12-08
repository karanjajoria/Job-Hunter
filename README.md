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
 │ CSV database per user          │              │  • apply to Ready jobs      │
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
| LLM | Google Gemini free tier, Groq, OpenRouter free models, or local Ollama | rate limits; see below |
| Jobs | Remotive, Greenhouse, Lever public APIs; Adzuna free key | fair-use limits |
| Alerts | Telegram bot, Gmail SMTP | none |
| Keep awake | Self-ping + a free uptime monitor (UptimeRobot or cron-job.org) | check their current free limits |
| Browser automation | Playwright (open source) | runs on your PC |

Anthropic and OpenAI are supported but are **paid**, so they are not the default.

## Features

- GitHub-style dashboard: stats, 14-day activity, searchable application table, CSV export, built-in manual
- Multi-user: separate data per user, invite-only sign-up, hashed passwords, CSRF protection, login throttling, encrypted API keys
- Per-job tailored resume (.docx) and cover note. The prompt forbids inventing experience.
- Dashboard buttons for the local worker, with live log and in-browser Submit/Skip review banners
- Automatic daily Naukri profile refresh and periodic Naukri discovery (while the agent runs)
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
- Forms with CAPTCHAs, login walls or custom questions can't be completed automatically.
- Free LLM tiers have daily and per-minute limits and some may use your prompts to improve their products. Your resume is personal data; read each provider's terms.
- CSV storage suits individuals and small groups.

## Layout

```
app.py              Flask app, routes, scheduler
core/               store (CSV, crypto, Drive) · jobs · llm · resume · pipeline · notify
templates/ static/  GitHub-style UI
worker/             agent.py · local_worker.py · config.py · start_agent.bat/.sh
scripts/            Google Drive token helper
render.yaml         Render blueprint
```

License: MIT.
