# JobPilot user manual

[TOC]

## What JobPilot does

1. **Finds** jobs matching your titles, locations, work mode and minimum package, from job boards and company career pages.
2. **Scores** each job against your resume and drops weak matches and duplicates.
3. **Tailors** your resume (plus a short cover note) for each job using an AI model.
4. **Applies** with your tailored resume, either when you press a button or fully automatically with **Autopilot**.
5. **Tracks** everything on the **Jobs** page and **notifies** you on Telegram or email.

The website runs on a free server. Browser work (Naukri, Indeed, application forms) runs through the **local agent** on your own computer, because those sites block cloud servers and need your login.

## Everything is free

| Part | Free option | Catch |
|---|---|---|
| Hosting | Render free web service | Sleeps after 15 idle minutes; disk is erased on restart |
| Permanent storage | Google Drive (15 GB) | One-time setup |
| AI model | **Groq** (recommended), Google Gemini, OpenRouter free models, Ollama on your PC | Rate limits; some free tiers may use prompts to improve products |
| Jobs | Remotive, RemoteOK, Greenhouse, Lever, Ashby, Workable; Adzuna free key; Naukri/Indeed via the agent | Fair-use limits |
| Alerts | Telegram bot, Gmail SMTP | none |
| Automation | Playwright, GitHub Actions (optional) | Runs on your PC; Actions has monthly free minutes |

Your resume is personal data. Read your AI provider's data terms before choosing.

## Quick start

1. Create your account.
2. **Resume & Profile**: upload your resume and fill in your details.
3. **Job Search**: add job titles and locations.
4. **Settings**: connect an AI model, then press **Save & test AI model**.
5. **Settings**: connect Telegram, then press **Save & send test notification**.
6. **Dashboard**: press **Search jobs now**; jobs appear on **Jobs**.
7. Install the local agent (below), then turn on **Autopilot**.

The **Get started** box on the Dashboard ticks these off for you.

## Sign in, password reset and security

- **Forgot your password?** On the sign-in page click **Forgot password?**, enter your email, and open the link we send. It works **once, for 1 hour**. You always see the same message whether or not the email exists.
- If the server has no email set up, the link is sent to your own **Telegram** (if you saved it in Settings). Otherwise ask the site owner: **Admin -> Create reset link** gives them a link to send you.
- **Change password** any time in Settings (bottom). Use 10+ characters.
- Sign-in and reset requests are rate limited. Your data is private to your account; API keys are stored encrypted.

## The pages

| Page | Use it to |
|---|---|
| **Dashboard** | See totals, Autopilot status, setup progress, and start a search or the agent's tasks |
| **Jobs** | Review every job, download tailored resumes, change statuses, export CSV |
| **Job Search** | Choose what to look for and where |
| **Resume & Profile** | Upload your resume; enter the details used on application forms |
| **Autopilot** | Turn on hands-free searching and applying, and set safety limits |
| **Settings** | Connect the AI model, notifications, job source keys; agent token; change password |
| **Admin** | (Owner only) see users and create password-reset links |
| **Help** | This manual |

Messages (saved, errors, results) pop up in the bottom-right corner of your screen wherever you are on the page, and the page keeps its scroll position. Click a message to dismiss it; errors stay longer.

## My data keeps disappearing

You almost never need to redo the Google Cloud setup. Work through this list:

1. **Dashboard / Settings -> Data storage.** It says whether storage is `local` or `gdrive` and whether Drive is **working**.
2. **Mode says `local`:** nothing is being saved to Drive. In Render -> Environment set `STORAGE=gdrive`, add `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REFRESH_TOKEN`, and redeploy. (Without Docker/disk, Render erases local files on every restart or sleep.)
3. **Mode is `gdrive` but status is PROBLEM:** the message tells you why.

| Message | Fix |
|---|---|
| Missing settings in Render: ... | Add the missing variable names exactly, then redeploy |
| invalid_grant / token expired | Your OAuth app is in *Testing*, which expires tokens after 7 days. In Google Cloud open **OAuth consent screen -> Publish app**, run `python scripts/get_google_token.py client_secret.json` again, paste the new `GOOGLE_REFRESH_TOKEN` into Render, redeploy |
| Google Drive API is not enabled | Google Cloud -> APIs & Services -> Library -> Google Drive API -> Enable (in the same project as your OAuth client) |
| Works, but old data is missing | You probably created a *new* OAuth client. Files made by one client are invisible to another. Use the original client ID/secret, or accept a fresh start |

4. As admin press **Test Google Drive** (Settings -> Data storage). It writes a test file and reads the folder.
5. After fixing, press **Back up everything to Drive now** to upload what is currently on the server (only possible if the server has not restarted since).
6. Not sure? Press **Download CSV** on the Jobs page now and then as your own backup.

## Redeploying without signing up again

Render's free disk is erased on every redeploy. In Render -> Environment set `ADMIN_EMAIL` and `ADMIN_PASSWORD` (10+ characters); JobPilot recreates that admin account on every start, and also refills your AI key and Telegram details if you add `LLM_API_KEY`, `LLM_PROVIDER`, `LLM_MODEL`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`. Your resume, job-search settings and jobs are only kept if **Google Drive storage** is working (next section).

## Set up permanent storage (Google Drive)

Render's free disk is erased on every restart. If the Dashboard shows a red "data will be erased" banner, follow INSTALL.md step 4 (Google Cloud OAuth, then set `STORAGE=gdrive`). Until then, your settings, API keys and Telegram details can disappear, which is the most common reason notifications or the AI "suddenly stop working".

## Connect an AI model

Go to **Settings -> 1. AI model**. Choose a provider (model and address fill in automatically), paste your key, press **Save & test AI model**. A pop-up tells you if it worked or the exact reason it failed.

### Groq (free, recommended)
1. Go to **console.groq.com** and sign up (no card needed).
2. Open **API Keys -> Create API Key**, name it `jobpilot`, copy the key (starts with `gsk_`). It is shown once.
3. In JobPilot choose **Groq (free tier)**. Keep the model `llama-3.3-70b-versatile` (if Groq says the model was retired, pick another from console.groq.com/docs/models).
4. Paste the key, press **Save & test AI model**.

Free limits are per minute and per day (about 12,000 tokens per minute on larger models). JobPilot waits and retries automatically, so tailoring several jobs takes a few minutes. Keep "Max new jobs per search" at 5-10. For more headroom try `llama-3.1-8b-instant`.

### xAI Grok
If you meant **Grok from xAI**: it has **no permanent free tier**. New console accounts have received promotional credits (about $25 at the time of writing, which can change), then it is pay-per-use.
1. Sign up at **console.x.ai**, check your credits, create an API key (starts with `xai-`).
2. Choose **xAI Grok** in JobPilot. Set Model to a current name from docs.x.ai (for example `grok-4.3`).
3. Paste the key and test.
If you want free, use Groq (a different company; similar-sounding name).

### Other free options
- **Google Gemini:** key at aistudio.google.com/apikey. Free-tier limits are small, and **model names change often** (old ones are retired). Use `gemini-3.5-flash-lite` (the default). For more precision try `gemini-3.6-flash` if your key allows it. If Google reports a model as retired, JobPilot switches to the replacement Google names and saves it. Press **Show available models** in Settings to see exactly what your key can use.
- **OpenRouter:** key at openrouter.ai/keys; pick a free model; low daily cap.
- **Ollama:** free and private, but only works if JobPilot itself runs on your own computer.

### If tailoring isn't working
Open **Jobs**; the **Notes** column says why each job wasn't tailored. Fix it, then press **Tailor now** on a job or **Tailor N pending resumes** for all.

| Message | Fix |
|---|---|
| No AI key saved | Paste the key in Settings and save |
| HTTP 401 / key rejected | Key is wrong or expired; create a new one; no spaces |
| HTTP 404 / model not found / "no longer available" | The model was retired. JobPilot usually switches by itself; otherwise press **Show available models**, pick one, and save |
| HTTP 429 / limit reached | Free limit hit; wait a few minutes or lower "Max new jobs"; JobPilot retries on its own |
| Could not read any text from your resume | Your PDF is a scan/image. Upload a DOCX or a PDF exported from Word/Google Docs |
| Empty reply | Pick a non-"thinking" model such as the Groq default |
| Settings vanished | Storage is `local`; set up Google Drive |

## Connect notifications

### Telegram (step by step)
1. In Telegram search **@BotFather**, send `/newbot`, choose a name and a username ending in `bot`. Copy the **token** it gives you (looks like `123456789:AAH...`).
2. **Open your new bot** (tap the link BotFather sends) and press **Start**. *A bot cannot message you until you do this.* This is the most common reason nothing arrives.
3. In JobPilot **Settings -> 2. Notifications** paste the token.
4. Press **Find my Telegram chat ID**. JobPilot saves the token, reads your chat ID from the bot, and fills it in.
5. Press **Save & send test notification**. A message should arrive within seconds.

| Pop-up says | Meaning |
|---|---|
| Bot token is invalid | Copy the token again from BotFather |
| Chat ID is wrong, or you never pressed Start | Press Start in your bot, then use **Find my Telegram chat ID** |
| Bot is valid but has no messages yet | Send "hi" to the bot, then try again |
| Telegram needs BOTH a token and a chat ID | Fill both |
| Saved but chat ID looks wrong | Chat IDs are numbers (groups start with `-`); don't type the bot's @name |

If nothing helps, check the Dashboard for the red storage banner: with local storage, restarts erase your token and chat ID.

### Email (optional)
Open "Or use email" and fill recipient, SMTP host, port, user and password. For Gmail: host `smtp.gmail.com`, port `587`, your address as user, and an **App Password** (Google Account -> Security -> 2-Step Verification -> App passwords), not your normal password.

### What you are notified about
New jobs found, every application the agent submits or fails, and "Autopilot paused" if your agent is offline for 36 hours.

## Resume & Profile

- Upload PDF or DOCX (Naukri accepts only these). The page shows how many characters were read. **Under 300 means the file is probably a scan and tailoring cannot work.**
- Fill in your details (name, phone, links, CTC, notice period, experience, city). The agent types these into application forms, so keep them accurate.

## Job Search

| Field | What it does |
|---|---|
| Job titles / keywords | Job must contain one in its title or opening text. Use broad terms (`Python`, `Data Engineer`) |
| Exclude words | Skips jobs containing any (`intern`, `unpaid`) |
| Locations | On-site/hybrid jobs must match; remote always passes |
| Work mode | Remote, hybrid, on-site |
| Minimum package (LPA) | Skips jobs whose listed salary is lower; unlisted salaries are kept |
| Minimum match score | 0-100: title match (up to 45) plus resume keyword overlap (up to 55). Start at 40 |
| Max new jobs per search | Caps jobs queued and tailored per search |
| Search every (hours) / Search automatically | Server-side schedule |
| Job boards | Remotive, RemoteOK, Adzuna (free keys in Settings) |
| Sites searched by your agent | Naukri, Indeed India (applying on Indeed is manual) |
| Company career pages | Enter the company's short name from `boards.greenhouse.io/<name>`, `jobs.lever.co/<name>`, `jobs.ashbyhq.com/<name>` or `apply.workable.com/<name>` |

Searches run automatically on the schedule, or press **Search jobs now** on the Dashboard. A job link is never added twice.

## Jobs

Every job found, with date, source, match score, resume and status. Search, filter by status, change status from the dropdown (saved instantly), download the tailored `.docx`, or **Download CSV**.

| Status | Meaning |
|---|---|
| To apply | Waiting (formerly called "Ready") |
| Applying | An agent has claimed it right now |
| Applied | Submitted and confirmed |
| Interview / Offer / Rejected | You update these as replies arrive |
| Skipped | Not applied automatically (see Notes: CAPTCHA, extra questions, external site) |
| Failed | Tried but not confirmed; check Notes |

CSV columns: id, date, title, company, location, mode, salary, source, url, match, status, resume_file, notes, applied_on.

## Tailored resumes

Each job gets a Word file that reorders and rewords your real experience for the posting, plus a cover note. The AI is instructed never to invent employers, dates, skills or numbers, but mistakes are possible: spot-check a few before trusting Autopilot. If tailoring fails, the job is still queued with your original resume.

## LaTeX resume

Want every resume in **your own LaTeX layout**? JobPilot can tailor your resume *inside your template* and give you a ready PDF plus the `.tex` source.

### Set it up (2 minutes)
1. Open **Resume & Profile -> LaTeX resume template**.
2. Upload your `.tex` file or paste it. It must be one complete file (`\documentclass` ... `\end{document}`). No sample yet? Click **Download a sample template** and edit it.
3. Press **Test that it compiles**. You get **Download preview PDF** to check the look.
4. Save. From now on every tailored resume uses your template.

Your template can hold your **real resume** (best: it is then the source of truth, and your Word/PDF resume becomes optional) or placeholder text, in which case your uploaded resume supplies the facts.

### What happens for each job
- Your **preamble** (packages, margins, fonts, macros) is kept exactly as is. The AI only rewrites the document body, using the commands your template already uses, reorders and rewords bullets and skills for the job, and never invents facts.
- JobPilot compiles it. If LaTeX reports an error, the error is sent back to the AI once to fix it.
- On the Jobs page you get **PDF** and **LaTeX** links. The PDF is what gets uploaded when applying.
- If it cannot be compiled, you still get the `.tex` (open it free on **overleaf.com**), and applying uses your original resume so nothing breaks.

### Where the PDF is built
| Setup | PDF? |
|---|---|
| Docker deployment (INSTALL.md, Option B) or your own PC/server with TeX Live | Yes, on the server |
| Plain Render (Option A) | No compiler on the server. Open **Resume & Profile**, tick **Compile PDFs online (free)**, save, and press **Test that it compiles**. PDFs are then built by free public services (texlive.net, with latex.ytotech.com as a backup). **Your resume text is sent to them.** The owner can also switch this on for everyone with `LATEX_REMOTE=1`. Prefer not to? Leave it off and compile the `.tex` files on overleaf.com. |

### Rules and safety
- Common packages work (titlesec, enumitem, hyperref, geometry, fullpage, fancyhdr, xcolor, tabularx, marvosym...). Exotic packages that are not installed make the test fail with a clear error.
- For security, templates (and AI output) that read or write files or run programs are rejected: `\write18`, `\immediate`, `\openin`, `\openout`, `\read`, `\input{...}` with a path, `shellesc`, `minted`, and similar. Plain `\input{glyphtounicode}` is fine.
- Keep it to a single `.tex` file with no images (images cannot be uploaded).
- Pdflatex-style templates work best; fontspec/XeLaTeX-only templates are not supported on the Docker setup.
- Smart quotes and dashes in AI output are converted to LaTeX automatically.

### LaTeX troubleshooting
| Message | Fix |
|---|---|
| The template must contain \documentclass | Paste the whole file, not a fragment |
| ...not allowed for security reasons | Remove that command from the template (often `\input{file}` or a shell package) |
| Your template does not compile: ! Undefined control sequence | A macro is missing; check the preamble you pasted is complete |
| This server has no LaTeX compiler | Tick **Compile PDFs online (free)** in Resume & Profile and test again; or use Option B (Docker); or compile the `.tex` on Overleaf |
| Could not make a PDF: ...unreachable | The online services are busy or down; try again later, use the other route above, or open the `.tex` in Overleaf |
| LaTeX saved but did not compile | The AI's edit broke after one repair try. Press **Tailor now** again, or use a stronger model |

## Local agent

### What it is
A small program (`worker/agent.py`) on your computer. Dashboard buttons call it, and with Autopilot ON it also works by itself: every 5 minutes it asks the server what to do, and runs it in a real browser window. It listens only on your own machine, accepts requests only from your JobPilot site with your token, and can run only four fixed tasks.

### Install
Run `worker/start_agent.bat` (Windows) or `bash worker/start_agent.sh` (Mac/Linux). Enter your JobPilot address and token (Settings -> 4) once. Leave the window open or minimized. To start at login: Windows `shell:startup` shortcut; Mac Login Items; Linux `@reboot` cron. See INSTALL.md.
For Autopilot, use a computer that is on most of the day. Use Chrome, Edge or Firefox for the dashboard (not Safari) and allow local network access if Chrome asks. Installing Google Chrome helps the agent avoid bot blocks.

### Dashboard buttons
| Button | Does |
|---|---|
| Collect jobs from Naukri/Indeed | Searches the sites chosen in Job Search and sends listings to the server to be filtered, scored and tailored |
| Apply to queued jobs | Opens each queued job, fills your details, uploads the tailored resume, and shows a **Submit / Skip** banner in the browser window |
| Refresh Naukri profile | Re-uploads your resume to Naukri so your profile shows as recently updated |
| Test browser sites | Checks Naukri and Indeed and prints a **DIAGNOSIS** (blocked? logged in? layout changed?). Screenshots go to `worker/diagnostics/` |

"Submit without asking me" skips the banner: risky, so prefer Autopilot's safer rules (below).

### First login
The first time, a Naukri login page opens. Log in yourself and click **Done**. The session stays in `worker/browser_profile` on your computer; your password is never stored by JobPilot.

### Naukri and Indeed notes
Naukri and Indeed have no public API and use bot protection, so this is the least reliable part. If something fails, press **Test browser sites** and read the DIAGNOSIS.

| Diagnosis | Fix |
|---|---|
| BLOCKED by bot protection | Wait a few hours; use home internet (no VPN); keep the window visible; install Chrome |
| NOT logged in | Press **Refresh Naukri profile** and log in |
| no job links / cards found | Open the screenshot in `worker/diagnostics/`. A CAPTCHA means blocked; a normal page means the site's layout changed and selectors need updating |

Jobs that say "Apply on company site" are Skipped; Naukri applications are marked Applied only when Naukri confirms; Indeed jobs are collected but you apply yourself.

## Server worker (no local program)

By default the browser work runs in a small program on your computer (the local agent). If you would rather not run anything locally, the **server can run the same browser worker itself**, controlled by one config file.

### Turn it on
1. Deploy with **Option B (Docker)** (INSTALL.md); it contains Chromium. The plain Render setup cannot do this.
2. Set `"worker_mode": "server"` in **`jobpilot.config.json`** in the repository (or the environment variable `WORKER_MODE=server`; the variable wins). Redeploy.
3. The Dashboard box now says **Server worker**. With **Autopilot ON** the server collects jobs, applies and refreshes Naukri on its own, per user, one browser task at a time.

### Naukri login on the server
A server has no screen to log in with, so give it your session instead: install the free **Cookie-Editor** browser extension, log in to naukri.com, **Export -> JSON**, and paste it into **Settings -> 5. Browser session cookies**. They are stored encrypted and used only by your own worker runs. Re-export if Naukri logs you out (usually every few weeks).

### Be realistic
- **Memory:** Chromium needs roughly 300-500 MB; Render's free 512 MB can run out of memory and restart. A paid instance, or a free VM/home computer with more RAM, is far more reliable.
- **Naukri and Indeed often block datacenter addresses** and may reject cookies used from a different location. Career-page applying works well from a server; Naukri is far more dependable from the local agent on your home internet.
- **No review window:** server applications are always automatic, protected by the Autopilot safety rules (required fields, CAPTCHA, confirmation, daily cap).
- A **home PC, Raspberry Pi or free cloud VM** running JobPilot in server mode (Option C in INSTALL.md) gives you "no local helper program" with a home internet address.

## Autopilot

**Autopilot** page -> tick **Turn Autopilot ON** and save. Then, with the agent running:
- Every N hours the agent collects Naukri/Indeed jobs; the server searches boards and career pages and tailors resumes.
- Every N hours the agent applies to up to 5 queued jobs, highest match first.
- Once a day it refreshes your Naukri profile (optional).
- You get a notification per application.

Settings: **minimum match %** (only apply above it), **maximum applications per day** (a hard cap enforced by the server across all workers), and the two intervals.

### Safety rules (always on in Autopilot)
An application is submitted only if: the match is above your threshold, every required field was filled, no CAPTCHA is present, and the daily cap isn't reached. After submitting, it is marked **Applied** only if the site shows a confirmation; otherwise **Failed**. Anything else is **Skipped** with a reason in Notes, for you to do by hand. Start with a daily cap of 5 and review the Jobs page for a few days.

### Optional: apply to career pages while your PC is off
`.github/workflows/cloud_apply.yml` runs the same apply task on GitHub's free cloud runners every 6 hours for **company career pages only** (Naukri/Indeed block cloud servers). In your GitHub repo: Settings -> Secrets and variables -> Actions -> add `JOBPILOT_URL` and `JOBPILOT_TOKEN`. It obeys the same Autopilot switch, limits and rules. Free minutes are limited and the server may take a minute to wake.

### What "fully automatic" can and cannot do
It cannot answer custom questions, solve CAPTCHAs, or log in for you, and it cannot work while your computer is off (except the career-page workflow above). Expect it to complete a good share of simple career-page and Naukri applications and to leave the rest for you.

## Daily routine
- **With Autopilot:** glance at your notifications, then check **Jobs** for Skipped/Failed items to finish by hand (2 minutes).
- **Without:** open Jobs, skim tailored resumes, press **Apply to queued jobs**, approve each form.

## Data, privacy and admin
- Each user's files live in their own folder; API keys and passwords you enter are stored encrypted. Keep your worker token private; regenerate it in Settings if exposed (then update `worker/config.json`).
- With Google Drive storage, files sync to a **JobPilot** folder in the owner's Drive. Drive copies are not encrypted except keys.
- **Owner:** share the app address and `INVITE_CODE` (Render -> Environment) to add users; set `REGISTRATION=closed` to stop sign-ups; never change `SECRET_KEY`; logs are in Render -> Logs.

## Troubleshooting

| Problem | Fix |
|---|---|
| Site takes a minute to load | Free server was asleep. Add the uptime monitor (INSTALL.md step 3); a running agent also keeps it awake |
| Settings/jobs vanished | Set up Google Drive storage |
| No pop-up appears | Hard-refresh (Ctrl+Shift+R) so the new page scripts load |
| No jobs found | Broaden keywords, lower minimum match, remove strict locations, check Dashboard -> last search |
| Tailoring skipped | Read Notes on the Jobs page; see "If tailoring isn't working" |
| No Telegram messages | Press Start in your bot, then **Find my Telegram chat ID**; check the storage banner |
| Server worker says it needs Docker | Deploy with Option B, or switch back to `"worker_mode": "agent"` |
| Reset email never arrives | Check spam; the owner must set `SMTP_*` variables (INSTALL.md) or use Admin -> Create reset link |
| Dashboard says agent not connected | Start `start_agent`; check the address in `worker/config.json`; use Chrome/Edge/Firefox; allow local network access |
| Agent: bad token / 401 | Copy the current token from Settings into `worker/config.json` |
| Autopilot isn't applying | Is it ON? Is the agent online? Is today's cap reached? Are there "To apply" jobs above your minimum match? |
| Apply "Not confirmed" | The site asked extra questions or changed; apply manually |
| Forgot password | Not self-service: the owner removes your row in `users.csv`; export your CSV first |

## Responsible use
Automating Naukri, Indeed or LinkedIn may violate their terms and can lead to restrictions; LinkedIn automation is not supported. Keep volumes low, review results, and never share your token. Every application goes out under your name: check tailored resumes for accuracy.
