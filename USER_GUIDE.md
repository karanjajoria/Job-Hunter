# JobPilot user manual

[TOC]

## 1. What JobPilot does

1. **Finds** jobs that match your keywords, locations, work mode and minimum package.
2. **Scores** each job against your resume and drops weak matches and duplicates.
3. **Tailors** your resume (and writes a short cover note) for each job using an LLM.
4. **Queues** the job as `Ready` and **notifies** you.
5. **Applies** when you press a button (a local agent on your computer fills the form; you approve).
6. **Tracks** everything in a table you can filter and export.

The website runs on a free server. The browser automation (applying, Naukri) runs on **your computer** through the *local agent*, because Naukri and Indeed block cloud servers.

## 2. Cost: everything is free

Hosting (Render free), code (GitHub), storage (Google Drive), jobs (public APIs and a free Adzuna key), alerts (Telegram or Gmail), keep-alive (a free uptime monitor), automation (Playwright). For the LLM use a **free** provider: Google Gemini, Groq, OpenRouter free models, or Ollama on your PC. Anthropic and OpenAI work but are paid.

Free-tier catches: Render sleeps after 15 idle minutes (first load takes about a minute) and wipes its disk on restart, so data lives in Google Drive. LLM free tiers have daily and per-minute limits, and some providers may use free-tier prompts to improve their products. Your resume contains personal data, so read the provider's terms.

## 3. Setup checklist

- [ ] Account created (Section 4)
- [ ] LLM key saved in **Settings** (Section 6.1)
- [ ] Notification channel saved and test received (6.3)
- [ ] Resume uploaded and keywords saved in **Preferences** (Section 5)
- [ ] **Run search now** produced jobs (Section 7)
- [ ] Local agent installed and showing "online" (Section 10)

## 4. Accounts and security

- **Sign up** needs an email, a password of 10 or more characters, and an invite code when the owner uses invite mode. The first account ever created is the admin and needs no code.
- **Sign in** is throttled to 10 attempts per 10 minutes. Sessions last 14 days. Use **Sign out** on shared computers.
- Your data is stored in your own folder; other users cannot see it. API keys and passwords you enter are stored encrypted.
- The **worker token** (Settings, bottom) lets the local agent read your queue and download your resume. Treat it like a password. To replace it, tick *Generate a new token* in Settings, save, then put the new token in `worker/config.json` on your computer.

## 5. Preferences page

| Field | What it does |
|---|---|
| **Resume** | PDF, DOCX or TXT up to 5 MB. Uploading again replaces it. Your original is never modified. |
| **Job titles / keywords** | A job must contain at least one in its title or opening description. Use short, broad terms such as `Python`, `Data Engineer`. One per line or comma-separated. Searches use the first 5. |
| **Exclude words** | Skips jobs whose title or opening description contains any of these (`intern`, `unpaid`). |
| **Locations** | On-site and hybrid jobs must mention one of these. Remote jobs always pass the location check. Leave empty for anywhere. |
| **Work mode** | Remote, hybrid, on-site. Only ticked modes are kept. |
| **Minimum package (LPA)** | Drops jobs whose listed salary is below this. Jobs with no listed salary are kept, since most don't list one. |
| **Minimum match score** | 0 to 100. Based on title match (up to 45 points) and keyword overlap with your resume (up to 55). Start at 40; raise it for fewer, better matches. |
| **Max new jobs per run** | Caps how many jobs are queued and tailored per search. Keep this at 5 to 10 on free LLM tiers. |
| **Search every (hours)** | How often automatic search runs. |
| **Search automatically** | Turns the scheduled search on or off. |
| **Remotive / Adzuna** | Which job sources to use. Adzuna needs free keys (Settings). |
| **Greenhouse / Lever boards** | Company career pages. If the URL is `boards.greenhouse.io/acme` or `jobs.lever.co/acme`, enter `acme`. Every opening is checked against your keywords. |
| **Your details** | Name, phone, links, CTC, notice period and so on. The local agent uses these to fill application forms, so keep them accurate. |

## 6. Settings page

### 6.1 LLM for resume tailoring
Pick a provider; the model and address fill in automatically. Paste your API key and save.

| Provider | Where to get a key | Notes |
|---|---|---|
| Google Gemini (default, free) | aistudio.google.com/apikey | Some models have small daily limits. Lower "Max new jobs per run". |
| Groq (free) | console.groq.com | Fast; rate limits apply. |
| OpenRouter (free models) | openrouter.ai/keys | Use free models only; daily cap is low. |
| Ollama (free) | ollama.com | Works only if JobPilot runs on your own computer. |
| Anthropic / OpenAI | their consoles | Paid. |

Model names change. If a run says tailoring failed, check the provider's model list and update the **Model** field.
When the free limit is hit mid-run, the remaining jobs are still queued with your base resume and the Notes column says so.

### 6.2 Adzuna keys (free)
Register at developer.adzuna.com, create an app, and paste the App ID and App key. This adds India-wide job search.

### 6.3 Notifications
**Telegram:** message @BotFather, send `/newbot`, paste the token. Send any message to your new bot, open `https://api.telegram.org/bot<TOKEN>/getUpdates` in a browser, and copy the number after `"chat":{"id":` into *Telegram chat ID*.
**Email:** fill *Send email to*, SMTP host, port, user and password. For Gmail: host `smtp.gmail.com`, port `587`, your address as user, and an **App Password** (Google Account → Security → 2-Step Verification → App passwords), not your normal password.
Press **Save and send test notification**. "No notification channel is configured" means a channel is missing a field (Telegram needs both token and chat ID; email needs all four fields plus the password).

You are notified when a search finds new jobs, when the worker reports a result (applied, skipped, failed), and when a run fails.

### 6.4 Worker token
Shown at the bottom of Settings. The agent asks for it once on first start.

## 7. Searching for jobs

- **Automatic:** every 15 minutes the server checks whether your search interval has passed and runs if so.
- **Manual:** **Overview → Run search now**. Results appear in Applications within a minute or two.
- A job link is never added twice.
- Sources: Remotive (remote jobs), Adzuna (needs keys), Greenhouse and Lever boards you list, and Naukri through the local agent (Section 10).

## 8. Overview and Applications pages

**Overview:** counts by status, a 14-day activity chart, last search time, when the local worker was last seen, when Naukri was last refreshed, and the latest jobs.

**Applications:** every job in your database.
- Search by title or company; filter by status.
- Change a job's status from its dropdown (saved immediately).
- **Tailored .docx** downloads the resume made for that job; "Base" means your original resume is used.
- **Download CSV** exports the whole table.

Statuses: `Ready` (waiting to be applied) · `Applied` · `Interview` · `Offer` · `Rejected` · `Skipped` · `Failed`.

CSV columns: id, date, title, company, location, mode, salary, source, url, match, status, resume_file, notes.

## 9. Tailored resumes
Each job gets a Word file that reorders and rewords your real experience to fit the posting, plus a short cover note. The instructions forbid inventing employers, dates, skills or numbers, but LLMs can still make mistakes. **Read it before you send it.** The plain formatting is deliberate so ATS systems read it cleanly; re-style it in Word if you like.

## 10. Local agent (the buttons on the dashboard)

### What it is
A small program on your computer (`worker/agent.py`) that listens on `127.0.0.1:8765`, reachable only from your own machine. The dashboard buttons call it, and it starts the worker, which opens a real browser window.
It only accepts requests that come from your JobPilot site **and** carry your token, and it can start only three fixed commands.

### Install and start
See INSTALL.md step 7: run `worker/start_agent.bat` (Windows) or `bash worker/start_agent.sh` (Mac/Linux). Enter your JobPilot address and worker token once. Keep the window open. To make it start at login, add it to your startup items (INSTALL.md).

### Requirements
Chrome, Edge or Firefox for the dashboard (Safari won't work). If Chrome asks to allow the site to access local network devices, choose **Allow**.
The dashboard's Local worker box tells you if the agent is not reachable.

### The buttons
| Button | What happens |
|---|---|
| **Find Naukri jobs** | Opens Naukri search pages for your first 5 keywords, collects listings, and sends them to JobPilot, which filters, scores, tailors and queues them. |
| **Apply to Ready jobs** | Opens up to 10 queued jobs one by one, fills your details, uploads the tailored resume, and shows a blue banner: **Submit** or **Skip**. Results are saved to the dashboard and notified. |
| **Refresh Naukri profile** | Re-uploads your resume to your Naukri profile so its "last updated" date refreshes. |

The log under the buttons shows live progress. Only one task runs at a time.
The checkbox **Submit without asking me** skips the banner. It can send wrong answers to employers and raises the risk of account restrictions. Start without it.

### First login
The first time a task needs Naukri, a login page appears in the browser window. Log in yourself. The session is saved in `worker/browser_profile` on your computer. Your password is never stored by JobPilot or sent to the server.

### What the apply task does for each site
- **Naukri:** clicks Apply. If Naukri doesn't confirm success (for instance it asks extra questions), the job is marked `Failed` with a note; finish it by hand.
- **Greenhouse, Lever and other career pages:** opens the page, clicks an Apply link if there is one, fills known fields (name, email, phone, links, CTC, notice period, experience, city), uploads the resume, then waits for your banner decision.
- Custom questions, CAPTCHAs and login walls are not handled. Those jobs end up `Skipped` or `Failed`; apply manually.

### Automatic background tasks
While the agent runs, it automatically runs **Refresh Naukri profile** every 24 hours and **Find Naukri jobs** every 12 hours, first run about 5 minutes after start. These run in a hidden browser window, never submit applications, and need a saved Naukri login. If the login has expired they fail with a note in the log; press the button manually once to log in again. To change or disable the schedule, create `worker/config.json` with `"schedule": {"refresh_hours": 24, "discover_hours": 0}` (0 disables a task) next to the existing `url` and `token` entries.
These tasks only run while your computer is on and the agent is running.

### Running by hand (optional)
In `worker/`: `python local_worker.py apply|refresh|discover`. In a terminal it asks `[y/N]` instead of showing a banner.

## 11. Recommended daily routine (5 minutes)
1. Open the dashboard (give it a minute if it was asleep).
2. Check **Applications** for new `Ready` jobs; skim the tailored resumes.
3. Press **Apply to Ready jobs** and approve or skip each form.
4. Update statuses as replies arrive (Interview, Offer, Rejected).

## 12. Staying visible on Naukri
Keep the agent running so the daily refresh happens, or press **Refresh Naukri profile** yourself once a day. Also keep your Naukri profile complete (headline, skills, current location, notice period). Don't run tasks more often than described: aggressive automation risks restrictions.

## 13. Data, backup and privacy
- Each user's files live in `data/user_data/<id>/`: `applications.csv`, `prefs.json`, encrypted `secrets.json`, your resume, and tailored resumes.
- With Google Drive storage these sync to a **JobPilot** folder in the owner's Drive after each change and are restored when the server starts. Drive files are not encrypted at rest except API keys, so the owner's Google account must be kept secure.
- Download your CSV from Applications any time. To delete an account, ask the owner to remove your folder and your row in `users.csv`.

## 14. For the owner/admin
- **Invite users:** share the app URL and the `INVITE_CODE` from Render → Environment.
- **Close sign-ups:** set `REGISTRATION=closed`.
- **Never change `SECRET_KEY`:** stored API keys become unreadable.
- **Server logs:** Render → your service → Logs.
- **Updates:** push to GitHub and Render redeploys.

## 15. Troubleshooting

| Problem | Fix |
|---|---|
| Site takes a minute to load | Render free tier was asleep. Add the uptime monitor (INSTALL.md step 3). |
| Settings or jobs vanished after a restart | Storage is `local`. Set `STORAGE=gdrive` (INSTALL.md step 4). |
| Google "access denied" / "unverified" | Add your Gmail as a test user, or publish the app; click Advanced → Go to JobPilot. |
| No jobs found | Use broader keywords, lower the minimum match, confirm Adzuna keys, remove strict locations, check Overview → Last search. |
| Tailoring skipped | Read the Notes column: missing key, wrong model name, or free limit reached. Lower "Max new jobs per run" or switch provider. |
| "No notification channel is configured" | Fill every required field for Telegram or email (6.3). |
| Local worker box says agent not running | Start `start_agent`; use Chrome/Edge/Firefox; allow local network access when asked; make sure the address in `worker/config.json` matches your site exactly, with no trailing path. |
| Agent says bad token / 401 | Copy the current token from Settings into `worker/config.json`. |
| Buttons are greyed out | A task is running, or the agent is offline. |
| Apply says "Not confirmed" on Naukri | Naukri asked extra questions or changed its page. Apply by hand. |
| "Resume upload field not found" | Naukri changed its layout; the selector in `worker/local_worker.py` needs updating. |
| Task fails with a login message | Press the button once manually and log in to Naukri in the window. |
| Forgot password | Not self-service: the owner must delete your row in `users.csv` so you can sign up again (your data folder is kept only if you reuse the same account, so export your CSV first). |

## 16. Responsible use
Automating Naukri, Indeed or LinkedIn may violate their terms and can lead to restrictions. Use the agent at your own risk, keep volumes low, review forms before submitting, and never share your token. JobPilot never invents experience on purpose; always check tailored resumes for accuracy.
