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

## 2b. Choose how to deploy

| | **A. Render native (step 2 above)** | **B. Render Docker** | **C. Your own PC / Raspberry Pi / free VM** |
|---|---|---|---|
| Cost | Free | Free | Free (your hardware) |
| Light and quick to deploy | Yes | Slower build (large image) | Manual |
| LaTeX PDF resumes built on the server | No (`.tex` only, or `LATEX_REMOTE=1`) | **Yes** | **Yes** (install TeX Live) |
| Browser worker runs on the server (no local program) | No (use the local agent, step 7) | **Yes** (`WORKER_MODE=server`) | **Yes** |
| Memory risk on the free 512 MB plan | None | **High when Chromium runs** | None on a PC with 2 GB+ |
| Naukri/Indeed reliability | Best via local agent | Often blocked (datacenter IP) | Good (home internet) |

**Option B steps:** push the repo, then in Render choose **New -> Blueprint**, select the repo and set the blueprint file path to `render.docker.yaml` (or **New -> Web Service**, Language **Docker**, plan **Free**). Everything else (invite code, Drive storage, uptime monitor) is the same as Option A. The first build takes several minutes.

**Option C steps** (Windows/Mac/Linux, Python 3.10+):
```bash
pip install -r requirements.txt -r requirements-server.txt
python -m playwright install chromium          # browser for the server worker
# install TeX Live (Linux: sudo apt install texlive-latex-extra texlive-fonts-recommended; Windows: MiKTeX; Mac: MacTeX or BasicTeX) for LaTeX PDFs
# set SECRET_KEY, WORKER_MODE=server (see "Environment variables"), then:
python app.py          # open http://localhost:5000
```
To reach it from your phone or keep it running, use a free tunnel or run it on an always-on machine. Free cloud VMs (for example Oracle Cloud's Always Free tier; check current terms and regional availability) also work.

### The config file
`jobpilot.config.json` in the repo root controls server behaviour. Environment variables (same name, upper-case) override it.
```json
{
  "worker_mode": "agent",
  "latex_remote": false
}
```
- `worker_mode`: `"agent"` = browser tasks run in the local program (step 7); `"server"` = the server runs them itself (Options B or C).
- `latex_remote`: `true` compiles LaTeX PDFs on texlive.net when the server has no compiler (sends resume text to them).

## 2c. Password-reset email (optional, free)
"Forgot password" needs the server to send email. With a Gmail account: Google Account -> Security -> 2-Step Verification -> **App passwords** -> create one. In Render -> Environment set `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USER=<your gmail>`, `SMTP_PASS=<app password>`, `SMTP_FROM=<your gmail>` and redeploy.
Without it, reset links go to the user's own Telegram (if set), and you (the admin) can create a link under **Admin** and send it to them.

## 2d. Keep your account across redeploys (no more sign-ups)
Render's free disk is erased on every redeploy, so an account created in the web page disappears. Two fixes, best used together:

1. **Owner account from settings (instant relief).** In Render -> Environment add:
   `ADMIN_EMAIL`, `ADMIN_PASSWORD` (10+ characters). On every start JobPilot creates this admin account if it is missing, so you just sign in. Optional extras, filled in only when missing: `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`. A password you later change inside the app is never overwritten.
2. **Google Drive storage (keeps everything).** Step 4 below. Without it, your resume, job-search settings, tracked jobs and tailored resumes are still erased on each redeploy, and only the account and keys from item 1 come back.

Other users you invite still need Drive storage to survive redeploys.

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
7. **Verify:** sign in as admin -> **Settings -> 6. Data storage** -> **Test Google Drive**. It must say "Google Drive works". The Dashboard shows a red banner whenever Drive stops saving. If it fails, see the Help page section "My data keeps disappearing".

## 5. Get a free AI key (Groq, recommended)
1. console.groq.com → sign up (no card) → **API Keys → Create API Key** → copy the `gsk_...` key (shown once).
2. In JobPilot: **Settings → AI model** → provider **Groq (free tier)**, model `llama-3.3-70b-versatile`, paste the key, press **Save & test AI model**. A pop-up confirms it works or gives the exact error.

Other options: Google Gemini (aistudio.google.com/apikey), OpenRouter free models, or Ollama (only if the app runs on your PC).
**xAI Grok** (console.x.ai) has no permanent free tier, only promotional credits; choose "xAI Grok" in the dropdown and a current model name from docs.x.ai if you want it. Free tiers have rate limits; JobPilot retries automatically, but keep "Max new jobs per search" at 5-10.

## 6. Connect Telegram, then the rest of Settings
1. In Telegram message **@BotFather** → `/newbot` → copy the token.
2. **Open your bot and press Start** (it cannot message you before this).
3. JobPilot → **Settings → Notifications**: paste the token → **Find my Telegram chat ID** → **Save & send test notification**.
Then **Resume & Profile** (upload resume, your details) and **Job Search** (titles, locations). Full field guide: the Help tab.

## 7. Install the local agent (one time, on your computer)
**Skip this step if you chose `worker_mode: server` (Option B or C).** The local agent is what makes the dashboard buttons work in the default setup.

**Windows:** double-click `worker/start_agent.bat`.
**Mac/Linux:** `bash worker/start_agent.sh`.

The first run creates a virtual environment, installs Playwright and Chromium, then asks for:
- your JobPilot address (`https://<your-service>.onrender.com`)
- your worker token (JobPilot → **Settings → 4. Local agent token**, at the bottom)

These are saved to `worker/config.json` on your computer, so you never need `export`. Leave the window open. On the dashboard the **Local worker** box should say "Agent online and idle".

**Start automatically at login (optional)**
- Windows: press Win+R, type `shell:startup`, and put a shortcut to `start_agent.bat` there.
- Mac: System Settings → General → Login Items → add `start_agent.sh`.
- Linux: add `@reboot bash /path/to/worker/start_agent.sh` to `crontab -e`.

**Browser notes:** use Chrome, Edge or Firefox. Safari blocks the page from reaching your computer. Recent Chrome versions ask whether the site may "access devices on your local network"; choose **Allow**.

## 7b. Turn on Autopilot
In JobPilot → **Autopilot**: tick **Turn Autopilot ON**, start with *max 5 applications per day* and *minimum match 60*, and save. The agent (step 7) then collects jobs, applies and refreshes Naukri on its own. Keep the agent computer on; check the Jobs page for Skipped/Failed items.

**Optional, PC-off career-page applying:** in your GitHub repo add secrets `JOBPILOT_URL` and `JOBPILOT_TOKEN` (Settings → Secrets and variables → Actions). `.github/workflows/cloud_apply.yml` then applies to company career pages every 6 hours. Naukri/Indeed stay on your PC.

## 8. First run checklist
1. Dashboard → **Search jobs now**; wait a minute; open **Jobs**.
2. **Collect jobs from Naukri/Indeed**: a browser window opens; log in to Naukri once; later runs reuse the session.
3. **Apply to queued jobs**: review each form in the browser window and click **Submit** or **Skip** on the blue banner.
4. Click **Test browser sites** first. It prints a DIAGNOSIS line telling you if Naukri blocks the browser or if you need to log in. Install Google Chrome if you can; the worker uses it automatically.
5. **Refresh Naukri profile** once to confirm it works.

## Environment variables
| Name | Purpose |
|---|---|
| `SECRET_KEY` | Required. Signs sessions, encrypts API keys |
| `REGISTRATION` | `open`, `invite` (default), `closed` |
| `INVITE_CODE` | Code new users need under `invite` |
| `STORAGE` | `local` or `gdrive` |
| `GOOGLE_CLIENT_ID/SECRET/REFRESH_TOKEN` | Drive credentials |
| `WORKER_MODE` | `agent` (default) or `server`; overrides `jobpilot.config.json` |
| `SMTP_HOST/PORT/USER/PASS/FROM` | Server email for password resets (2c) |
| `LATEX_REMOTE` | `1` = compile PDFs on texlive.net when no local compiler |
| `DISABLE_SCHEDULER` | `1` turns off background jobs |

**Setting variables locally** (only for running `python app.py` yourself): bash `export SECRET_KEY=...`; PowerShell `$env:SECRET_KEY = "..."`; cmd `set SECRET_KEY=...`.

## Updating
Push to GitHub; Render redeploys automatically. Your data stays in Drive when `STORAGE=gdrive`.

## Troubleshooting
See the Troubleshooting section of `USER_GUIDE.md`.
