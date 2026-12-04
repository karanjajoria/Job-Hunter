# JobPilot

A self-hostable, multi-user job-search assistant. Upload your resume once, set your preferences, and JobPilot finds matching jobs, tailors your resume to each one with an LLM, queues applications, tracks everything in a CSV database, and notifies you.

## How it works

```
 Render (free web service)                      Your computer (optional worker)
 ┌───────────────────────────────┐              ┌────────────────────────────┐
 │ Flask dashboard + user manual │◄── HTTPS ───►│ Playwright, visible browser│
 │ Job search (Remotive, Adzuna, │  token auth  │ • applies to queued jobs   │
 │   Greenhouse, Lever boards)   │              │ • refreshes Naukri profile │
 │ LLM resume tailoring          │              │ • collects Naukri results  │
 │ CSV database per user         │              └────────────────────────────┘
 │ Telegram / email alerts       │
 │ Scheduler + keep-alive ping   │──► optional mirror to Google Drive
 └───────────────────────────────┘
```

Why two parts: Render's free tier has 512 MB RAM and no persistent disk, which is not enough to run a logged-in browser reliably, and Naukri/Indeed block datacenter IPs. The worker runs where you are logged in.

## Features

- GitHub-style dashboard: stats, 14-day activity, searchable and filterable application table, CSV export
- Multi-user with per-user data folders, invite-only registration, hashed passwords, CSRF protection, login throttling, encrypted API keys
- Tailored resume (.docx) and cover note per job. The prompt forbids inventing experience.
- Storage: local disk or Google Drive mirror (survives Render restarts)
- LLM: Anthropic or any OpenAI-compatible API (OpenAI, Groq, OpenRouter, local Ollama)
- Keep-alive: self-ping every 10 minutes while awake. Pair with a free external monitor (see INSTALL.md).
- Built-in User Manual page

## Quick start (local)

```bash
pip install -r requirements.txt
export SECRET_KEY=$(python -c "import secrets;print(secrets.token_urlsafe(48))")
python app.py          # http://localhost:5000, the first account becomes admin
```

Deploy to Render: see **[INSTALL.md](INSTALL.md)**. Day-to-day usage: **[USER_GUIDE.md](USER_GUIDE.md)**.

## Honest limitations

- Naukri and Indeed have no public job or apply API, and their terms restrict automation. Automated applying and profile refresh can get an account flagged. The worker is opt-in, slow by design, and asks you to confirm each submission unless you pass `--auto-submit`. You are responsible for how you use it.
- Third-party page layouts change. Worker selectors may need updating.
- Greenhouse, Lever and generic career forms often contain custom questions or CAPTCHAs; those jobs fall back to "review and submit yourself".
- CSV storage suits individuals and small groups, not heavy concurrent use.

## Layout

```
app.py            Flask app, routes, scheduler
core/             store (CSV, crypto, Drive) · jobs · llm · resume · pipeline · notify
templates/ static/ GitHub-style UI
worker/           local Playwright worker
scripts/          Google Drive token helper
render.yaml       Render blueprint
```

License: MIT.
