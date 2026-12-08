"""search -> filter -> score -> tailor resume -> queue for apply -> notify."""
import logging, re, threading, time
from datetime import datetime
from . import jobs as J, llm, notify, resume, store

log = logging.getLogger("jobpilot")
RUNNING, _lock = set(), threading.Lock()

SYSTEM = ("You are an expert resume writer. Tailor the candidate's resume to the job description. "
          "RULES: never invent employers, titles, dates, degrees, skills or metrics that are not in the "
          "original resume. Only reorder, rephrase and emphasise real content, and mirror relevant keywords "
          "from the job where they truthfully apply. Output Markdown only: '# Name', a one-line contact line, "
          "'## Summary', '## Skills', '## Experience' (bullets), '## Education'. After a line containing only "
          "'---COVER---' add a 100-word cover note.")

def _tok(t): return set(re.findall(r"[a-z][a-z+#.\-]{2,}", t.lower()))

def score(job, kws, rtoks):
    th = any(k in job["title"].lower() for k in kws)
    jt = _tok(job["title"] + " " + job["description"][:3000])
    ov = len(jt & rtoks) / max(1, min(len(jt), 60))
    return int(min(100, 45 * th + 55 * min(1, ov * 2)))

def keep(job, prefs):
    kws = [k.lower() for k in prefs["roles"] if k]
    hay = (job["title"] + " " + job["description"][:600]).lower()
    if kws and not any(k in hay for k in kws): return False
    if any(x.lower() in hay for x in prefs["exclude"] if x): return False
    if prefs["modes"] and job["mode"] not in prefs["modes"]: return False
    locs = [l.lower() for l in prefs["locations"] if l]
    jl = job["location"].lower()
    if locs and jl and job["mode"] != "remote" and not any(l in jl for l in locs): return False
    m = re.search(r"(\d+(?:\.\d+)?)\s*lpa", job.get("salary", "").lower())
    if m and prefs["min_salary_lpa"] and float(m.group(1)) < prefs["min_salary_lpa"]: return False
    return True

def tailor(uid, job, base_text, prefs):
    key = store.get_secret(uid, "llm_key")
    if not key and not llm.is_local(prefs["llm"]): return None, "No LLM key set"
    out = llm.complete(prefs["llm"], key, SYSTEM,
                       f"JOB: {job['title']} at {job['company']}\n{job['description'][:4000]}\n\nRESUME:\n{base_text[:8000]}")
    body, _, cover = out.partition("---COVER---")
    return body.strip(), cover.strip()

def process_jobs(uid, found, prefs=None):
    prefs = prefs or store.load_prefs(uid)
    bp = store.base_resume(uid); text = resume.extract_text(bp) if bp else ""
    kws, rtoks = [k.lower() for k in prefs["roles"] if k], _tok(text)
    seen = store.known_urls(uid); added = []; llm_ok = True
    ranked = sorted(({**j, "match": score(j, kws, rtoks)} for j in found if j["url"] and keep(j, prefs)),
                    key=lambda j: -j["match"])
    for j in ranked:
        if len(added) >= prefs["max_per_run"]: break
        if j["url"] in seen or j["match"] < prefs["min_match"]: continue
        seen.add(j["url"]); fname = ""; note = ""
        if text and llm_ok:
            try:
                body, cover = tailor(uid, j, text, prefs)
                if body:
                    aid = store.add_app(uid, title=j["title"], company=j["company"], location=j["location"],
                        mode=j["mode"], salary=j["salary"], source=j["source"], url=j["url"],
                        match=j["match"], status="Ready")
                    fname = f"resumes/{aid}.docx"
                    resume.md_to_docx(body, store.udir(uid) / fname)
                    (store.udir(uid) / f"resumes/{aid}.cover.txt").write_text(cover or "")
                    store.update_app(uid, aid, resume_file=fname); added.append(j); time.sleep(4); continue
                note = cover or ""
            except Exception as e:
                note = f"Tailoring failed: {str(e)[:120]}"; log.warning(note)
                if "429" in str(e): llm_ok = False; note = "LLM free-tier limit reached; used base resume"
        store.add_app(uid, title=j["title"], company=j["company"], location=j["location"], mode=j["mode"],
                      salary=j["salary"], source=j["source"], url=j["url"], match=j["match"],
                      status="Ready", notes=note or "Using base resume")
        added.append(j)
    return added

def run_for_user(uid):
    with _lock:
        if uid in RUNNING: return None
        RUNNING.add(uid)
    try:
        prefs = store.load_prefs(uid)
        secrets = {"adzuna_id": store.get_secret(uid, "adzuna_id"), "adzuna_key": store.get_secret(uid, "adzuna_key")}
        added = process_jobs(uid, J.search(prefs, secrets), prefs)
        prefs = store.load_prefs(uid); prefs["last_run"] = datetime.utcnow().isoformat(timespec="minutes")
        store.save_prefs(uid, prefs)
        if added:
            lines = [f"- {a['title']} @ {a['company']} ({a['match']}%) {a['url']}" for a in added[:8]]
            notify.send(uid, f"JobPilot: {len(added)} new jobs ready to apply", "\n".join(lines))
        return len(added)
    except Exception as e:
        log.exception("run failed"); notify.send(uid, "JobPilot run failed", str(e)[:300]); return None
    finally:
        RUNNING.discard(uid)
