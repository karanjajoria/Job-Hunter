"""Job discovery via public APIs/feeds (no scraping of login-walled sites on the server)."""
import logging, re
import requests

log = logging.getLogger("jobpilot")
UA = {"User-Agent": "JobPilot/1.0 (personal job-search assistant)"}

def _get(url, **kw):
    r = requests.get(url, headers=UA, timeout=20, **kw); r.raise_for_status(); return r.json()

def _mode(text):
    t = (text or "").lower()
    return "remote" if re.search(r"remote|work from home|wfh", t) else "hybrid" if "hybrid" in t else "onsite"

def _job(title, company, location, url, desc, source, salary="", mode=None):
    return {"title": title or "", "company": company or "", "location": location or "", "url": url or "",
            "description": re.sub(r"<[^>]+>", " ", desc or "")[:6000], "source": source,
            "salary": salary, "mode": mode or _mode(f"{title} {location}")}

def remotive(kws):
    out = []
    for k in kws[:5]:
        for j in _get("https://remotive.com/api/remote-jobs", params={"search": k, "limit": 30}).get("jobs", []):
            out.append(_job(j["title"], j["company_name"], j.get("candidate_required_location"),
                            j["url"], j.get("description"), "Remotive", j.get("salary", ""), "remote"))
    return out

def adzuna(kws, locs, app_id, app_key, min_lpa):
    out = []
    for k in kws[:5]:
        for loc in (locs or [""])[:3]:
            p = {"app_id": app_id, "app_key": app_key, "what": k, "where": loc,
                 "results_per_page": 30, "content-type": "application/json"}
            if min_lpa: p["salary_min"] = int(min_lpa * 100000)
            for j in _get("https://api.adzuna.com/v1/api/jobs/in/search/1", params=p).get("results", []):
                sal = f"{int(j['salary_min'] / 100000)} LPA" if j.get("salary_min") else ""
                out.append(_job(j["title"], j.get("company", {}).get("display_name"),
                                j.get("location", {}).get("display_name"), j["redirect_url"],
                                j.get("description"), "Adzuna", sal))
    return out

def greenhouse(slug):
    d = _get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs", params={"content": "true"})
    return [_job(j["title"], slug, j.get("location", {}).get("name"), j["absolute_url"],
                 j.get("content"), "Greenhouse") for j in d.get("jobs", [])]

def lever(slug):
    return [_job(j["text"], slug, j.get("categories", {}).get("location"), j["hostedUrl"],
                 j.get("descriptionPlain"), "Lever", mode=_mode(j.get("workplaceType")))
            for j in _get(f"https://api.lever.co/v0/postings/{slug}", params={"mode": "json"})]

def remoteok():
    return [_job(j["position"], j.get("company"), j.get("location") or "Remote", j["url"], j.get("description"), "RemoteOK",
                 f"USD {j['salary_min']}-{j['salary_max']}" if j.get("salary_min") else "", "remote")
            for j in _get("https://remoteok.com/api") if isinstance(j, dict) and j.get("position")]

def ashby(slug):
    d = _get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}")
    return [_job(j["title"], slug, j.get("location"), j.get("jobUrl") or j.get("applyUrl"), j.get("descriptionPlain"), "Ashby",
                 mode="remote" if j.get("isRemote") else None) for j in d.get("jobs", [])]

def workable(slug):
    d = _get(f"https://apply.workable.com/api/v1/widget/accounts/{slug}", params={"details": "true"})
    return [_job(j["title"], slug, ", ".join(x for x in (j.get("city"), j.get("country")) if x), j.get("url") or j.get("shortlink"),
                 j.get("description"), "Workable", mode="remote" if j.get("telecommuting") else None) for j in d.get("jobs", [])]

def search(prefs, secrets):
    kws = [k for k in prefs["roles"] if k]
    out = []
    if not kws: return out
    tasks = []
    if prefs["remotive"]: tasks.append(("Remotive", lambda: remotive(kws)))
    if prefs["adzuna"] and secrets.get("adzuna_id"):
        tasks.append(("Adzuna", lambda: adzuna(kws, prefs["locations"], secrets["adzuna_id"],
                                               secrets["adzuna_key"], prefs["min_salary_lpa"])))
    if prefs.get("remoteok"): tasks.append(("RemoteOK", remoteok))
    tasks += [(f"Ashby:{s}", lambda s=s: ashby(s)) for s in prefs.get("ashby", [])]
    tasks += [(f"Workable:{s}", lambda s=s: workable(s)) for s in prefs.get("workable", [])]
    tasks += [(f"Greenhouse:{s}", lambda s=s: greenhouse(s)) for s in prefs["greenhouse"]]
    tasks += [(f"Lever:{s}", lambda s=s: lever(s)) for s in prefs["lever"]]
    for name, fn in tasks:
        try: out += fn()
        except Exception as e: log.warning("source %s failed: %s", name, e)
    return out
