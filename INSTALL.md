# Installation guide (owner)

Follow in order. Total time: about 25 minutes.

## 1. Put the code on GitHub
```bash
cd jobpilot
git init && git add . && git commit -m "JobPilot"
git branch -M main
git remote add origin https://github.com/<you>/jobpilot.git
git push -u origin main
```
Make the repo **private** if it will hold anything personal. `.gitignore` already excludes `data/` and `.env`.

## 2. Deploy on Render
1. Render dashboard → **New → Blueprint** → select your repo. It reads `render.yaml` (free plan).
2. After the first deploy, open **Environment** and note `INVITE_CODE` (auto-generated). `SECRET_KEY` is auto-generated too. **Never change `SECRET_KEY` later**: it decrypts the stored API keys.
3. Open your URL (`https://jobpilot-xxxx.onrender.com`) → **Create an account**. The first account becomes admin and needs no invite code. Then set `REGISTRATION=closed` if it is only for you.

## 3. Keep it awake
Render free services sleep after 15 minutes with no inbound traffic. The app pings itself every 10 minutes while running, but if it ever sleeps it cannot wake itself. Add a free external monitor:
- UptimeRobot (or cron-job.org) → HTTP monitor on `https://<your-app>.onrender.com/healthz`, every 5 minutes.

A single always-on free service uses about 744 of the 750 free monthly hours. Do not run a second free service in the same workspace.

## 4. Make data survive restarts (Google Drive)
Render's free disk is wiped on every restart/deploy, so use Drive:
1. Google Cloud Console → new project → enable **Google Drive API**.
2. **OAuth consent screen**: External, add yourself as a test user. **Credentials → Create OAuth client ID → Desktop app** → download `client_secret.json`.
3. On your computer: `pip install google-auth-oauthlib && python scripts/get_google_token.py client_secret.json`, sign in, copy the three printed values.
4. In Render → Environment set `STORAGE=gdrive`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REFRESH_TOKEN`. Redeploy.
A folder named **JobPilot** appears in your Drive. Files sync after each write and are restored at startup. Contents are not encrypted at rest in Drive except API keys, so keep that account secure.

## 5. Configure the app (Settings page)
- **LLM**: Anthropic key (default model `claude-sonnet-5-5`) or an OpenAI-compatible provider. Local Ollama only works if the app runs on your own machine.
- **Adzuna** (free keys at developer.adzuna.com): enables India-wide job search.
- **Telegram**: create a bot with @BotFather, paste the token; message the bot, then get your chat ID from `https://api.telegram.org/bot<token>/getUpdates`. Or fill SMTP (Gmail needs an App Password).
- Click **Save and send test notification**.

## 6. Preferences
Upload your resume, add job titles, locations, work mode, minimum LPA, optional Greenhouse/Lever company slugs, and your form details. Click **Run search now** on Overview.

## 7. Local worker (apply + Naukri visibility)
On your computer:
```bash
cd worker
pip install -r requirements.txt && playwright install chromium
export JOBPILOT_URL=https://<your-app>.onrender.com
export JOBPILOT_TOKEN=<token from Settings page>
python local_worker.py discover     # collect Naukri results (log in once in the window)
python local_worker.py apply        # reviews each form, asks before submitting
python local_worker.py refresh      # bump Naukri profile freshness
```
Schedule `refresh` once a day and `apply` once or twice a day with cron / Task Scheduler. Do not run it more often: aggressive automation risks account restrictions.

## Environment variables
| Name | Purpose |
|---|---|
| `SECRET_KEY` | Required. Signs sessions, encrypts API keys |
| `REGISTRATION` | `open`, `invite` (default) or `closed` |
| `INVITE_CODE` | Code new users need when `invite` |
| `STORAGE` | `local` or `gdrive` |
| `GOOGLE_*` | Drive credentials from step 4 |
| `DISABLE_SCHEDULER` | `1` to turn off background jobs |

## Troubleshooting
- **Blank dashboard after redeploy**: you are on `STORAGE=local`; switch to `gdrive`.
- **No jobs found**: check keywords are broad ("Python"), min match score ≤ 40, Adzuna keys saved.
- **Tailoring skipped**: notes column says why (missing key, quota). The base resume is used instead.
- **Logs**: Render → your service → Logs.
