#!/usr/bin/env python3
"""JobPilot worker. Normally started by the dashboard buttons through agent.py; can also be run by hand:
  python local_worker.py apply|refresh|discover [--auto-submit] [--limit N]
A real browser window opens. Log in to Naukri yourself once; the session is kept in ./browser_profile.
Passwords are never stored or sent to the server. Third-party page layouts change, so selectors may need edits."""
import argparse, os, re, sys, tempfile, time
from pathlib import Path
import requests
from playwright.sync_api import sync_playwright
from config import HERE, load_config

CFG = load_config()
URL, H = CFG["url"], {"Authorization": f"Bearer {CFG['token']}"}
HEADLESS = os.environ.get("JP_HEADLESS") == "1"
FIELDS = [(r"first.?name", "first"), (r"last.?name", "last"), (r"full.?name|^name$|your name", "full_name"),
          (r"e-?mail", "email"), (r"phone|mobile", "phone"), (r"linkedin", "linkedin"), (r"github", "github"),
          (r"website|portfolio", "website"), (r"current.*(ctc|salary|compensation)", "current_ctc"),
          (r"expected.*(ctc|salary|compensation)", "expected_ctc"), (r"notice", "notice_period"),
          (r"years.*experience|experience.*years", "years_exp"), (r"city|location", "city")]
BANNER = """([m, y, n]) => { window.__jp = null; const d = document.createElement('div');
 d.style.cssText = 'position:fixed;top:0;left:0;right:0;z-index:2147483647;background:#0969da;color:#fff;padding:10px 16px;font:14px sans-serif;display:flex;gap:12px;align-items:center';
 d.append(m); for (const [t, v] of [[y, 'y'], [n, 'n']]) { const b = document.createElement('button');
 b.textContent = t; b.style.cssText = 'padding:4px 14px;cursor:pointer;font-weight:600'; b.onclick = () => { window.__jp = v; d.remove(); }; d.append(b); }
 document.body.append(d); }"""

def api(method, path, **kw):
    r = requests.request(method, URL + path, headers=H, timeout=60, **kw); r.raise_for_status(); return r

def download(path_, name):
    p = Path(tempfile.gettempdir()) / name; p.write_bytes(api("GET", path_).content); return str(p)

def ask(page, msg, yes="Submit", no="Skip"):
    """Ask the user: terminal prompt if run by hand, otherwise a banner inside the browser window."""
    if sys.stdin.isatty(): return input(f"\n{msg} [y/N] ").lower() == "y"
    if HEADLESS: return False
    page.evaluate(BANNER, [msg, yes, no])
    page.wait_for_function("window.__jp !== null", timeout=900000)
    return page.evaluate("window.__jp") == "y"

def fill_form(page, prof, resume_path):
    parts = (prof.get("full_name") or "").split(); prof = {**prof, "first": parts[0] if parts else "", "last": " ".join(parts[1:])}
    for el in page.query_selector_all("input:not([type=hidden]):not([type=file]):not([type=checkbox]):not([type=radio]):not([type=submit]), textarea"):
        try:
            label = el.evaluate("e => (e.labels && e.labels[0]) ? e.labels[0].innerText : ''")
            hint = " ".join(filter(None, [el.get_attribute(a) for a in ("name", "id", "placeholder", "aria-label")])) + " " + label
            for rx, key in FIELDS:
                if re.search(rx, hint, re.I) and prof.get(key) and not el.input_value():
                    el.fill(str(prof[key])); break
        except Exception: pass
    for f in page.query_selector_all("input[type=file]"):
        try: f.set_input_files(resume_path); break
        except Exception: pass

def apply_one(page, job, prof, auto):
    page.goto(job["url"], wait_until="domcontentloaded"); time.sleep(3)
    resume_path = download(f"/api/resume/{job['id']}", f"resume_{job['id']}.docx")
    if "naukri.com" in job["url"]:
        btn = page.get_by_role("button", name=re.compile(r"^\s*Apply\s*$", re.I))
        if btn.count() == 0: return "Skipped", "No direct Apply button (external site or already applied)"
        btn.first.click(); time.sleep(4)
        if page.get_by_text(re.compile(r"successfully applied|application (was )?sent|already applied", re.I)).count():
            return "Applied", "Naukri confirmed"
        return "Failed", "Not confirmed (maybe a questionnaire). Check Naukri and apply manually"
    for t in ("Apply", "Apply Now", "Apply for this job"):
        b = page.get_by_role("link", name=re.compile(t, re.I))
        if b.count(): b.first.click(); time.sleep(2); break
    fill_form(page, prof, resume_path)
    if not auto and not ask(page, f"Review the form for '{job['title']}' at {job['company']}, then:", "Submit", "Skip"):
        return "Skipped", "Skipped at review"
    sub = page.get_by_role("button", name=re.compile(r"submit|apply", re.I))
    if sub.count() == 0: return "Failed", "Submit button not found; apply manually"
    sub.last.click(); time.sleep(4); return "Applied", "Submitted via worker"

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["apply", "refresh", "discover"])
    ap.add_argument("--auto-submit", action="store_true"); ap.add_argument("--limit", type=int, default=10)
    a = ap.parse_args()
    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(str(HERE / "browser_profile"), headless=HEADLESS)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        if a.cmd == "apply":
            prof = api("GET", "/api/profile").json()["profile"]; queue = api("GET", "/api/queue").json()[: a.limit]
            print(f"{len(queue)} job(s) in the Ready queue.")
            for job in queue:
                try: st, note = apply_one(page, job, prof, a.auto_submit)
                except Exception as e: st, note = "Failed", str(e)[:150]
                api("POST", "/api/result", json={"id": job["id"], "status": st, "notes": note}); print(f"{st}: {job['title']} - {note}")
                time.sleep(8)  # slow on purpose: avoids rate limits and bot detection
        elif a.cmd == "refresh":
            page.goto("https://www.naukri.com/mnjuser/profile", wait_until="domcontentloaded"); time.sleep(4)
            if "login" in page.url and not ask(page, "Log in to Naukri in this window, then click Done.", "Done", "Cancel"):
                sys.exit("Naukri login needed. Run 'Refresh Naukri' from the dashboard once and log in.")
            page.goto("https://www.naukri.com/mnjuser/profile", wait_until="domcontentloaded"); time.sleep(4)
            f = page.query_selector("input[type=file]")
            if not f: sys.exit("Resume upload field not found; the Naukri page layout may have changed.")
            f.set_input_files(download("/api/resume/base", "base_resume.pdf")); time.sleep(6)
            api("POST", "/api/heartbeat", json={"naukri_refreshed": True}); print("Naukri profile refreshed.")
        else:
            roles = api("GET", "/api/profile").json()["roles"]; found = []
            for r in roles[:5]:
                page.goto(f"https://www.naukri.com/{re.sub(r'[^a-z0-9]+', '-', r.lower()).strip('-')}-jobs", wait_until="domcontentloaded"); time.sleep(4)
                for c in page.query_selector_all(".srp-jobtuple-wrapper")[:20]:
                    t = c.query_selector("a.title"); co = c.query_selector(".comp-name"); lo = c.query_selector(".locWdth")
                    if t: found.append({"title": t.inner_text(), "company": co.inner_text() if co else "", "url": t.get_attribute("href"),
                                        "location": lo.inner_text() if lo else "", "source": "Naukri", "description": c.inner_text()})
            print(f"Found {len(found)} listings. Sent to JobPilot; new jobs queued:", api("POST", "/api/ingest", json={"jobs": found}).json()["added"])
        ctx.close()

if __name__ == "__main__": main()
