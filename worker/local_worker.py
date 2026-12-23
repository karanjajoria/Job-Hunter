#!/usr/bin/env python3
"""JobPilot worker (browser automation). Normally started by agent.py (dashboard buttons or Autopilot), or by hand:
  python local_worker.py apply|refresh|discover|diagnose [--autopilot] [--auto-submit] [--limit N] [--only career]
Log in to Naukri yourself once; the session is kept in ./browser_profile. Passwords are never stored or sent to the server.
Third-party pages change, so selectors may need edits. Run 'diagnose' (dashboard: Test browser sites) when something fails."""
import argparse, os, random, re, sys, tempfile, time
from pathlib import Path
from urllib.parse import quote_plus
import requests
from playwright.sync_api import sync_playwright
from config import HERE, load_config

CFG = load_config()
URL, H = CFG["url"], {"Authorization": f"Bearer {CFG['token']}"}
HEADLESS, BG = os.environ.get("JP_HEADLESS") == "1", os.environ.get("JP_BG") == "1"
BROWSER_SITES = ("naukri.com", "indeed.", "linkedin.com")
FIELDS = [(r"first.?name", "first"), (r"last.?name", "last"), (r"full.?name|^name$|your name", "full_name"),
          (r"e-?mail", "email"), (r"phone|mobile", "phone"), (r"linkedin", "linkedin"), (r"github", "github"),
          (r"website|portfolio", "website"), (r"current.*(ctc|salary|compensation)", "current_ctc"),
          (r"expected.*(ctc|salary|compensation)", "expected_ctc"), (r"notice", "notice_period"),
          (r"years.*experience|experience.*years", "years_exp"), (r"city|location", "city")]
CARD_SELS = [".srp-jobtuple-wrapper", "article.jobTuple", ".cust-job-tuple", "div[class*='jobTuple']"]
CONFIRM = re.compile(r"thank you for (applying|your application)|application (has been |was )?(submitted|received|sent)|successfully (applied|submitted)|we.ve received your application", re.I)
REQUIRED_JS = """() => { let n = 0; const vis = e => e.offsetParent !== null;
 document.querySelectorAll('input[required],textarea[required],select[required],[aria-required="true"]').forEach(e => {
   if (!vis(e) || e.type === 'hidden') return;
   if (e.type === 'file') { if (!e.files.length) n++; return; }
   if (e.type === 'checkbox') { if (!e.checked) n++; return; }
   if (e.type === 'radio') return;
   if (!e.value) n++; });
 new Set([...document.querySelectorAll('input[type=radio][required]')].map(r => r.name)).forEach(nm => {
   if (!document.querySelector('input[type=radio][name="' + nm + '"]:checked')) n++; });
 return n; }"""
BANNER = """([m, y, n]) => { window.__jp = null; const d = document.createElement('div');
 d.style.cssText = 'position:fixed;top:0;left:0;right:0;z-index:2147483647;background:#0969da;color:#fff;padding:10px 16px;font:14px sans-serif;display:flex;gap:12px;align-items:center';
 d.append(m); for (const [t, v] of [[y, 'y'], [n, 'n']]) { const b = document.createElement('button');
 b.textContent = t; b.style.cssText = 'padding:4px 14px;cursor:pointer;font-weight:600'; b.onclick = () => { window.__jp = v; d.remove(); }; d.append(b); }
 document.body.append(d); }"""

def api(method, path, **kw):
    """Retries so a sleeping free Render server has time to wake up."""
    for i in range(4):
        try:
            r = requests.request(method, URL + path, headers=H, timeout=90, **kw)
            if r.status_code >= 500 and i < 3: time.sleep(15); continue
            r.raise_for_status(); return r
        except (requests.ConnectionError, requests.Timeout):
            if i == 3: raise
            time.sleep(15)

def download(path_, name):
    data = api("GET", path_).content
    ext = ".pdf" if data[:4] == b"%PDF" else ".docx" if data[:2] == b"PK" else ".txt"
    p = Path(tempfile.gettempdir()) / (Path(name).stem + ext); p.write_bytes(data); return str(p)

def pause(a=2.0, b=4.5): time.sleep(random.uniform(a, b))
def slug(t): return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")

def first_text(el, sels):
    for sel in sels:
        x = el.query_selector(sel)
        if x and x.inner_text().strip(): return x.inner_text().strip()
    return ""

def blocked(page):
    try: t = (page.title() + " " + page.inner_text("body")[:400]).lower()
    except Exception: return False
    return any(k in t for k in ("access denied", "reference #", "unusual activity", "just a moment", "verify you are human"))

def open_site(page, url, home):
    """Visit the home page first (sets the cookies bot checks expect), then the target."""
    host = home.split("/")[2]
    if host not in page.url:
        page.goto(home, wait_until="domcontentloaded"); pause(3, 6); page.mouse.wheel(0, random.randint(300, 900)); pause(1, 2)
    page.goto(url, wait_until="domcontentloaded"); pause(3, 6)
    if blocked(page):
        raise RuntimeError(f"{host} blocked this browser (Access Denied/verification). Wait a few hours, use your normal home internet "
                           "(no VPN), keep the window visible, and run 'Test browser sites'.")

def ask(page, msg, yes="Submit", no="Skip"):
    if sys.stdin.isatty(): return input(f"\n{msg} [y/N] ").lower() == "y"
    if HEADLESS or BG: return False
    page.evaluate(BANNER, [msg, yes, no]); page.wait_for_function("window.__jp !== null", timeout=900000)
    return page.evaluate("window.__jp") == "y"

def fill_form(page, prof, resume_path):
    parts = (prof.get("full_name") or "").split(); prof = {**prof, "first": parts[0] if parts else "", "last": " ".join(parts[1:])}
    for el in page.query_selector_all("input:not([type=hidden]):not([type=file]):not([type=checkbox]):not([type=radio]):not([type=submit]), textarea"):
        try:
            label = el.evaluate("e => (e.labels && e.labels[0]) ? e.labels[0].innerText : ''")
            hint = " ".join(filter(None, [el.get_attribute(a) for a in ("name", "id", "placeholder", "aria-label")])) + " " + label
            for rx, key in FIELDS:
                if re.search(rx, hint, re.I) and prof.get(key) and not el.input_value(): el.fill(str(prof[key])); break
        except Exception: pass
    for f in page.query_selector_all("input[type=file]"):
        try: f.set_input_files(resume_path); break
        except Exception: pass

def guard(page):
    """Reasons it is unsafe to submit unattended."""
    if page.query_selector("iframe[src*='recaptcha'], iframe[src*='hcaptcha'], .g-recaptcha, .h-captcha"): return "CAPTCHA present; apply manually"
    n = page.evaluate(REQUIRED_JS)
    return f"{n} required question(s) need your own answer; apply manually" if n else ""

def apply_one(page, job, prof, auto):
    url = job["url"]
    if "indeed." in url or "linkedin.com" in url: return "Skipped", "Complete this one yourself on the site (link saved)"
    page.goto(url, wait_until="domcontentloaded"); pause(3, 5)
    resume_path = download(f"/api/resume/{job['id']}", f"resume_{job['id']}")
    if "naukri.com" in url:
        if blocked(page): raise RuntimeError("Naukri blocked this browser (Access Denied)")
        if "login" in page.url: raise RuntimeError("Not logged in to Naukri. Click 'Refresh Naukri profile' once and log in.")
        if page.get_by_text(re.compile(r"apply on company site", re.I)).count(): return "Skipped", "Applies on the company site; open the link and apply there"
        btn = page.locator("#apply-button")
        if btn.count() == 0: btn = page.get_by_role("button", name=re.compile(r"^\s*Apply\s*$", re.I))
        if btn.count() == 0: return "Skipped", "No direct Apply button (already applied or external)"
        btn.first.click(); time.sleep(4)
        if page.get_by_text(re.compile(r"successfully applied|application (was )?sent|already applied", re.I)).count(): return "Applied", "Naukri confirmed"
        return "Failed", "Not confirmed (maybe a questionnaire). Check Naukri and apply manually"
    for t in ("Apply", "Apply Now", "Apply for this job"):
        b = page.get_by_role("link", name=re.compile(t, re.I))
        if b.count(): b.first.click(); pause(2, 3); break
    fill_form(page, prof, resume_path)
    why = guard(page)
    if auto:
        if why: return "Skipped", why
    elif not ask(page, f"Review the form for '{job['title']}' at {job['company']}, then:", "Submit", "Skip"): return "Skipped", "Skipped at review"
    sub = page.get_by_role("button", name=re.compile(r"submit|apply", re.I))
    if sub.count() == 0: return "Failed", "Submit button not found; apply manually"
    sub.last.click(); time.sleep(6)
    if CONFIRM.search(page.inner_text("body")[:3000]) or re.search(r"confirm|thank|submitted|success", page.url, re.I): return "Applied", "Submitted and confirmed"
    return "Failed", "Submit clicked but no confirmation seen; check your email or the site"

def collect_naukri(page, roles, locs, found):
    for r in roles[:3]:
        for loc in locs[:2] or [""]:
            url = f"https://www.naukri.com/{slug(r)}-jobs" + (f"-in-{slug(loc)}" if loc else "")
            open_site(page, url, "https://www.naukri.com/"); page.mouse.wheel(0, 1500); pause(1, 2)
            cards = next((c for c in (page.query_selector_all(s) for s in CARD_SELS) if c), [])
            for c in cards[:25]:
                t = c.query_selector("a.title") or c.query_selector("a[href*='job-listings']")
                if t: found[t.get_attribute("href")] = {"title": t.inner_text().strip(), "url": t.get_attribute("href"), "source": "Naukri", "description": c.inner_text(),
                    "company": first_text(c, [".comp-name", "a.comp-name", "[class*='comp-name']"]), "location": first_text(c, [".locWdth", ".loc-wrap", "[class*='locWdth']"])}
            if not cards:
                for l in page.query_selector_all("a[href*='job-listings']")[:25]:
                    if l.inner_text().strip(): found[l.get_attribute("href")] = {"title": l.inner_text().strip(), "url": l.get_attribute("href"), "source": "Naukri", "description": l.inner_text()}
            print(f"Naukri {url}: {len(cards)} cards"); pause(4, 8)

def collect_indeed(page, roles, locs, found):
    for r in roles[:3]:
        for loc in locs[:2] or [""]:
            url = f"https://in.indeed.com/jobs?q={quote_plus(r)}" + (f"&l={quote_plus(loc)}" if loc else "")
            open_site(page, url, "https://in.indeed.com/"); pause(1, 2)
            n = 0
            for c in page.query_selector_all("div.job_seen_beacon")[:25]:
                a = c.query_selector("h2 a")
                if not a: continue
                href = a.get_attribute("href") or ""; href = "https://in.indeed.com" + href if href.startswith("/") else href; n += 1
                found[href] = {"title": a.inner_text().strip(), "url": href, "source": "Indeed", "description": c.inner_text(),
                               "company": first_text(c, ["[data-testid='company-name']", ".companyName"]), "location": first_text(c, ["[data-testid='text-location']", ".companyLocation"])}
            print(f"Indeed {url}: {n} cards"); pause(4, 8)

SAMESITE = {"no_restriction": "None", "none": "None", "lax": "Lax", "strict": "Strict"}

def load_cookies(ctx):
    """Server mode: import browser cookies exported by the user (Cookie-Editor JSON) so the server is 'logged in'."""
    f = os.environ.get("JP_COOKIES")
    if not f: return
    import json
    out = []
    for c in json.loads(Path(f).read_text()):
        if not c.get("name") or not c.get("domain"): continue
        d = {"name": c["name"], "value": str(c.get("value", "")), "domain": c["domain"], "path": c.get("path", "/"),
             "secure": bool(c.get("secure", True)), "httpOnly": bool(c.get("httpOnly", False))}
        if c.get("expirationDate"): d["expires"] = float(c["expirationDate"])
        if str(c.get("sameSite", "")).lower() in SAMESITE: d["sameSite"] = SAMESITE[str(c["sameSite"]).lower()]
        out.append(d)
    if out: ctx.add_cookies(out); print(f"Imported {len(out)} login cookies.")

def launch(pw):
    args = ["--disable-blink-features=AutomationControlled"] + (["--start-minimized"] if BG else [])
    if os.environ.get("JP_SERVER") == "1": args += ["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"]
    profile = os.environ.get("JP_PROFILE_DIR") or str(HERE / "browser_profile")
    kw = dict(headless=HEADLESS, ignore_default_args=["--enable-automation"], args=args, viewport={"width": 1366, "height": 850})
    try: ctx = pw.chromium.launch_persistent_context(profile, channel="chrome", **kw)
    except Exception: ctx = pw.chromium.launch_persistent_context(profile, **kw)
    load_cookies(ctx); return ctx

def diagnose(page):
    out = HERE / "diagnostics"; out.mkdir(exist_ok=True); verdict = []
    for name, url in [("naukri_home", "https://www.naukri.com/"), ("naukri_search", "https://www.naukri.com/python-developer-jobs"),
                      ("naukri_profile", "https://www.naukri.com/mnjuser/profile"), ("indeed_search", "https://in.indeed.com/jobs?q=python")]:
        page.goto(url, wait_until="domcontentloaded"); pause(5, 7); page.screenshot(path=str(out / f"{name}.png"))
        b = blocked(page); print(f"[{name}] url={page.url}\n  title={page.title()!r} blocked={b}")
        if b: verdict.append(f"{name}: BLOCKED by bot protection"); continue
        if name == "naukri_search":
            n = len(page.query_selector_all("a[href*='job-listings']")); print(f"  job-listing links: {n}")
            if n == 0: verdict.append("naukri_search: no job links found")
        if name == "naukri_profile":
            li = "login" not in page.url; print(f"  logged in: {li}; file inputs: {len(page.query_selector_all('input[type=file]'))}")
            if not li: verdict.append("naukri_profile: NOT logged in (use Refresh Naukri profile)")
        if name == "indeed_search":
            n = len(page.query_selector_all("div.job_seen_beacon")); print(f"  job cards: {n}")
            if n == 0: verdict.append("indeed_search: no job cards found")
    print("\nDIAGNOSIS:", "; ".join(verdict) if verdict else "all checks passed"); print(f"Screenshots saved in {out}")

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["apply", "refresh", "discover", "diagnose"])
    ap.add_argument("--auto-submit", action="store_true"); ap.add_argument("--autopilot", action="store_true")
    ap.add_argument("--limit", type=int, default=10); ap.add_argument("--min-match", type=int, default=0)
    ap.add_argument("--only", choices=["all", "career"], default="all"); a = ap.parse_args()
    queue = []
    if a.cmd == "apply":   # fetch first: no browser needed when nothing is queued
        q = {"limit": a.limit, "only": a.only, **({"autopilot": 1} if a.autopilot else {"min_match": a.min_match})}
        queue = api("GET", "/api/queue", params=q).json(); print(f"{len(queue)} job(s) to apply to.")
        if not queue: return
    with sync_playwright() as pw:
        ctx = launch(pw); page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            if a.cmd == "apply":
                prof = api("GET", "/api/profile").json()["profile"]; auto = a.auto_submit or a.autopilot
                for job in queue:
                    try: st, note = apply_one(page, job, prof, auto)
                    except Exception as e: st, note = "Failed", str(e)[:150]
                    api("POST", "/api/result", json={"id": job["id"], "status": st, "notes": note}); print(f"{st}: {job['title']} - {note}"); pause(8, 15)
            elif a.cmd == "refresh":
                open_site(page, "https://www.naukri.com/mnjuser/profile", "https://www.naukri.com/")
                if "login" in page.url:
                    if not ask(page, "Log in to Naukri in this window, then click Done.", "Done", "Cancel"): sys.exit("Naukri login needed. Click 'Refresh Naukri profile' on the dashboard once and log in.")
                    open_site(page, "https://www.naukri.com/mnjuser/profile", "https://www.naukri.com/")
                f = page.query_selector("input#attachCV") or page.query_selector("input[type=file]")
                if not f: sys.exit("Resume upload field not found; Naukri's layout may have changed. Run 'Test browser sites'.")
                path = download("/api/resume/base", "base_resume")
                if path.endswith(".txt"): sys.exit("Naukri accepts PDF/DOC/DOCX only. Upload your resume as PDF or DOCX in Resume & Profile.")
                f.set_input_files(path)
                try: page.get_by_text(re.compile(r"success|uploaded|updated", re.I)).first.wait_for(timeout=15000)
                except Exception: sys.exit("Upload sent but Naukri did not confirm it. Check 'Last updated' on your Naukri profile.")
                api("POST", "/api/heartbeat", json={"naukri_refreshed": True}); print("Naukri profile refreshed (confirmed).")
            elif a.cmd == "discover":
                prof = api("GET", "/api/profile").json(); found = {}; errs = []
                for src, fn in (("naukri", collect_naukri), ("indeed", collect_indeed)):
                    if src in prof["browser_sources"]:
                        try: fn(page, prof["roles"], prof["locations"], found)
                        except Exception as e: errs.append(f"{src}: {e}"); print(f"{src} failed: {e}")
                if not found: sys.exit("No listings collected. " + " | ".join(errs) + " Run 'Test browser sites' to see why.")
                print(f"Collected {len(found)} listings; server is filtering and tailoring them now:", api("POST", "/api/ingest", json={"jobs": list(found.values())}).json()["accepted"])
            else: diagnose(page)
        finally: ctx.close()

if __name__ == "__main__": main()
