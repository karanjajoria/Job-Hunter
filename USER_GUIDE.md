# JobPilot user manual

## 1. First steps
1. **Create an account** with your email and a 10+ character password. Ask the owner for an invite code if required.
2. Open **Preferences**, upload your resume (PDF, DOCX or TXT), and fill in what you want.
3. Open **Settings**, add an LLM API key and a notification channel, then send a test.
4. On **Overview**, choose **Run search now**.

## 2. Preferences explained
| Field | What it does |
|---|---|
| Job titles / keywords | A job must contain at least one in its title or opening description |
| Exclude words | Jobs containing any of these are skipped |
| Locations | On-site and hybrid jobs must match one. Remote jobs always pass |
| Work mode | Remote, hybrid, on-site filter |
| Minimum package (LPA) | Skips jobs whose listed salary is lower. Jobs with no listed salary are kept |
| Minimum match score | Score out of 100 from title match and overlap with your resume. 40 is a good start |
| Max new jobs per run | Caps how many jobs are queued and tailored each run |
| Career pages | Add company slugs for Greenhouse or Lever boards to watch their openings |
| Your details | Used to fill application forms |

## 3. The dashboard
- **Overview**: totals by status, 14-day activity, last search time, worker and Naukri status.
- **Applications**: every job in your CSV database. Search, filter by status, change status from the dropdown, download the tailored resume, or export the full CSV.

### Statuses
`Ready` found and waiting for you or the worker · `Applied` · `Interview` · `Offer` · `Rejected` · `Skipped` · `Failed`

## 4. Applying
**Without the worker:** open a job link, download its tailored resume, apply on the site, then set the status to **Applied**.

**With the local worker** (see INSTALL.md step 7): it reads your `Ready` queue, opens each job in a real browser, fills your details, uploads the tailored resume, and asks you to confirm before submitting. Results come back to the dashboard and you get a notification. Always check the form before confirming, since some forms have extra questions.

## 5. Tailored resumes
Each job gets a `.docx` that re-orders and rewords **your real experience** to fit the posting. Read it before you send it. Nothing is invented by design, but LLMs can make mistakes. If tailoring fails, the job is still queued with your original resume and the Notes column explains why.

## 6. Notifications
You are notified when a search finds new jobs, when the worker reports a result, and when a run fails. Telegram and email are supported.

## 7. Staying visible on Naukri
Run `python local_worker.py refresh` daily on your computer. It re-uploads your resume, which refreshes your profile's "last updated" date. The Overview page shows when it last ran. Also keep your Naukri profile complete: skills, headline, and current location.

## 8. Privacy and safety
- Your files live in your own folder; other users cannot see them.
- API keys are stored encrypted. Never share your worker token: it can read your queue and resume. Regenerate it in Settings if exposed.
- Use a strong, unique password. Sign out on shared computers.
- Automating Naukri, Indeed or LinkedIn may violate their terms. Use the worker sparingly and at your own risk.

## 9. FAQ
**No jobs appeared.** Use broader keywords, lower the minimum match, make sure the search ran (Overview → Last search).
**Duplicates?** A job link is never added twice.
**Can I delete my data?** Ask the owner to delete your folder and row from `users.csv`, or export your CSV first from Applications.
**Free server is slow on the first visit.** It may have been asleep; wait up to a minute.
