# Installation guide (owner)

About 40 minutes. Every service used is free. Follow in order.

## 0. You need
A GitHub account, a Render account, a Google account, Python 3.10+ on your computer, and a free LLM key (step 5).

## 1. Put the code on GitHub
```bash
cd jobpilot
git init && git add . && git commit -m "JobPilot"
git branch -M main
git remote add origin https://github.com/<you>/jobpilot.git
git push -u origin main
```
Make the repo **private**. `.gitignore` already excludes `data/`, `.env`, `worker/config.json`, and the browser profile. Never commit `client_secret.json`.

## 2. Deploy on Render (free)
1. Render dashboard → **New → Blueprint** → choose your repo. It reads `render.yaml` (plan: free).
2. Open the service → **Environment** and note the generated `INVITE_CODE`. **Never change `SECRET_KEY`** afterwards: it decrypts stored API keys.
3. Open `https://<your-service>.onrender.com` → **Create an account**. The first account becomes admin and needs no invite code. If the site is only for you, set `REGISTRATION=closed`.

## 3. Keep it awake
Render spins a free service down after 15 minutes without inbound traffic. The app pings itself every 10 minutes while running, but a sleeping app cannot wake itself. Add a free monitor (UptimeRobot or cron-job.org) that requests `https://<your-service>.onrender.com/healthz` every 5 minutes.
One always-on free service uses about 744 of the 750 free hours per month, so do not run a second free service in the same workspace.

## 4. Make data survive restarts (Google Drive, free)
Render's free disk is wiped on every restart, redeploy or spin-down. Use Drive:
1. console.cloud.google.com → new project → **APIs & Services → Library → Google Drive API → Enable**.
2. **OAuth consent screen / Google Auth Platform**: audience **External**; fill app name and your email; add your Gmail as a **test user**.
3. **Credentials → Create credentials → OAuth client ID → Desktop app**. Copy the client ID and secret, and download the JSON as `client_secret.json`.
4. On your computer: `pip install google-auth-oauthlib`, then `python scripts/get_google_token.py client_secret.json`. Sign in; on the "unverified app" page click **Advanced → Go to JobPilot**. Copy the three printed values.
5. Back on the consent screen click **Publish app** (otherwise the token expires after 7 days). The `drive.file` scope needs no Google review.
6. Render → Environment: `STORAGE=gdrive`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REFRESH_TOKEN`. Redeploy.
A **JobPilot** folder appears in your Drive after the first save.

## 5. Get a free LLM key
Pick one (model names and limits change; check the provider's page if a call fails):
- **Google Gemini** (default): aistudio.google.com/apikey. Free tier, no card. Some models allow only a few requests per day, so keep "Max new jobs per run" small (5-10).
- **Groq**: console.groq.com → API keys. Free tier with rate limits.
- **OpenRouter**: openrouter.ai/keys. Free models only (low daily request cap).
- **Ollama**: fully free but only works when JobPilot itself runs on your computer.

## 6. Configure in the web app
Sign in → **Settings**: choose the provider, paste the key, save. Add a notification channel (Telegram or email) and press **Save and send test notification**. Then **Preferences**: upload your resume and fill in titles, locations, mode, minimum LPA and your form details. Details for every field are in the User manual (the in-app tab).

## 7. Install the local agent (one time, on your computer)
This is what makes the dashboard buttons work.

**Windows:** double-click `worker/start_agent.bat`.
**Mac/Linux:** `bash worker/start_agent.sh`.

The first run creates a virtual environment, installs Playwright and Chromium, then asks for:
- your JobPilot address (`https://<your-service>.onrender.com`)
- your worker token (JobPilot → **Settings → Local worker token**, at the bottom of the page)

These are saved to `worker/config.json` on your computer, so you never need `export`. Leave the window open. On the dashboard the **Local worker** box should say "Agent online and idle".

**Start automatically at login (optional)**
- Windows: press Win+R, type `shell:startup`, and put a shortcut to `start_agent.bat` there.
- Mac: System Settings → General → Login Items → add `start_agent.sh`.
- Linux: add `@reboot bash /path/to/worker/start_agent.sh` to `crontab -e`.

**Browser notes:** use Chrome, Edge or Firefox. Safari blocks the page from reaching your computer. Recent Chrome versions ask whether the site may "access devices on your local network"; choose **Allow**.

## 8. First run checklist
1. Dashboard → **Run search now**; wait a minute; open **Applications**.
2. **Find Naukri jobs**: a browser window opens; log in to Naukri once; later runs reuse the session.
3. **Apply to Ready jobs**: review each form in the browser window and click **Submit** or **Skip** on the blue banner.
4. **Refresh Naukri profile** once to confirm it works.

## Environment variables
| Name | Purpose |
|---|---|
| `SECRET_KEY` | Required. Signs sessions, encrypts API keys |
| `REGISTRATION` | `open`, `invite` (default), `closed` |
| `INVITE_CODE` | Code new users need under `invite` |
| `STORAGE` | `local` or `gdrive` |
| `GOOGLE_CLIENT_ID/SECRET/REFRESH_TOKEN` | Drive credentials |
| `DISABLE_SCHEDULER` | `1` turns off background jobs |

**Setting variables locally** (only for running `python app.py` yourself): bash `export SECRET_KEY=...`; PowerShell `$env:SECRET_KEY = "..."`; cmd `set SECRET_KEY=...`.

## Updating
Push to GitHub; Render redeploys automatically. Your data stays in Drive when `STORAGE=gdrive`.

## Troubleshooting
See the Troubleshooting section of `USER_GUIDE.md`.
