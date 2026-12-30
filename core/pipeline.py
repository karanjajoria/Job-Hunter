"""search -> filter -> score -> tailor resume -> queue for apply -> notify."""
import logging, re, threading, time
from datetime import datetime
from . import jobs as J, latex, llm, notify, resume, store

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

def _complete(uid, prefs, key, system, prompt, **kw):
    """llm.complete, but if the provider reports the model as retired, switch to its suggested replacement and save that."""
    try: return llm.complete(prefs["llm"], key, system, prompt, **kw)
    except llm.ModelRetired as e:
        old = prefs["llm"]["model"]; prefs["llm"]["model"] = e.suggestion
        out = llm.complete(prefs["llm"], key, system, prompt, **kw)
        fresh = store.load_prefs(uid); fresh["llm"]["model"] = e.suggestion; store.save_prefs(uid, fresh)
        log.info("AI model %s was retired; switched to %s", old, e.suggestion); return out

def tailor(uid, job, base_text, prefs):
    if not base_text.strip():
        raise RuntimeError("Could not read any text from your resume (scanned/image PDF?). Upload a DOCX or a text-based PDF in Resume & Profile.")
    key = store.get_secret(uid, "llm_key")
    if not key and not llm.is_local(prefs["llm"]): raise RuntimeError("No AI key saved. Add one in Settings -> AI model.")
    out = _complete(uid, prefs, key, SYSTEM,
                       f"JOB: {job['title']} at {job['company']}\n{job.get('description', '')[:4000]}\n\nRESUME:\n{base_text[:8000]}")
    body, _, cover = out.partition("---COVER---")
    if len(body.strip()) < 200: raise RuntimeError("The AI returned an unusably short resume. Try a different model.")
    return body.strip(), cover.strip()

def base_text(uid):
    bp = store.base_resume(uid)
    if not bp: return store.get_template(uid)   # a LaTeX resume with real content is itself the source of facts
    try: return resume.extract_text(bp)
    except Exception: return ""

def _key(uid, prefs):
    key = store.get_secret(uid, "llm_key")
    if not key and not llm.is_local(prefs["llm"]): raise RuntimeError("No AI key saved. Add one in Settings -> AI model.")
    return key

def tailor_latex(uid, job, tpl, facts, prefs):
    """Returns (tex, pdf_bytes_or_None, cover, problem). problem is '' when a PDF was produced."""
    if not facts.strip(): raise RuntimeError("No resume content found. Upload your resume or a LaTeX resume with real content.")
    key = _key(uid, prefs); preamble = tpl[: tpl.index("\\begin{document}")]
    prompt = f"JOB: {job['title']} at {job['company']}\n{job.get('description', '')[:4000]}\n\nTEMPLATE (.tex):\n{tpl}\n\nCANDIDATE FACTS:\n{facts[:8000]}"
    out = _complete(uid, prefs, key, latex.SYSTEM_TEX, prompt, max_tokens=6000)
    body, cover = latex.split_body(out)
    for attempt in (0, 1):
        tex = latex.normalize(preamble + body); latex.check_safe(tex)
        ok, pdf, msg = latex.compile_pdf(tex, remote=prefs.get("latex_online", False))
        if ok or msg == "no-compiler" or attempt == 1: break
        out = _complete(uid, prefs, key, latex.SYSTEM_TEX, prompt + f"\n\nYOUR PREVIOUS BODY FAILED TO COMPILE:\n{body}\n\nERRORS:\n{msg}\n\nFix the errors. Output the corrected body only, then ---COVER--- as before.", max_tokens=6000)
        body, cover2 = latex.split_body(out); cover = cover2 or cover
    return tex, (pdf if ok else None), cover, ("" if ok else msg)

def tailor_app(uid, aid, prefs=None, text=None):
    """Tailor the resume for one tracked job (LaTeX template if the user has one, otherwise a Word file). Returns (ok, message)."""
    prefs = prefs or store.load_prefs(uid); a = store.get_app(uid, aid)
    if not a: return False, "Job not found."
    job = {"title": a["title"], "company": a["company"], "description": store.job_text(uid, aid)}
    facts = text if text is not None else base_text(uid); tpl = store.get_template(uid); d = store.udir(uid)
    try:
        if tpl:
            tex, pdf, cover, problem = tailor_latex(uid, job, tpl, facts, prefs)
            (d / f"resumes/{aid}.tex").write_text(tex, encoding="utf-8"); (d / f"resumes/{aid}.cover.txt").write_text(cover or "")
            store.sync(d / f"resumes/{aid}.tex"); store.sync(d / f"resumes/{aid}.cover.txt")
            if pdf:
                (d / f"resumes/{aid}.pdf").write_bytes(pdf); store.sync(d / f"resumes/{aid}.pdf"); store.update_app(uid, aid, resume_file=f"resumes/{aid}.pdf", notes=""); return True, "Tailored LaTeX resume and PDF created."
            note = ("LaTeX saved; no PDF compiler. Tick 'Compile PDFs online' in Resume & Profile, or open the .tex on Overleaf. Your original resume is used for applying." if problem == "no-compiler"
                    else f"LaTeX saved but did not compile: {problem.splitlines()[0][:100] if problem else 'unknown'}")
            store.update_app(uid, aid, resume_file=f"resumes/{aid}.tex", notes=note); return True, note
        if not facts.strip():
            raise RuntimeError("Could not read any text from your resume (scanned/image PDF?). Upload a DOCX or a text-based PDF in Resume & Profile.")
        body, cover = tailor(uid, job, facts, prefs); fname = f"resumes/{aid}.docx"
        resume.md_to_docx(body, d / fname); (d / f"resumes/{aid}.cover.txt").write_text(cover or "")
        store.sync(d / fname); store.sync(d / f"resumes/{aid}.cover.txt")
        store.update_app(uid, aid, resume_file=fname, notes=""); return True, "Tailored resume created."
    except Exception as e:
        msg = str(e)[:220]; store.update_app(uid, aid, notes=f"Not tailored: {msg}"); log.warning("tailor failed: %s", msg)
        return False, msg

def tailor_pending(uid, limit=10):
    prefs, text = store.load_prefs(uid), base_text(uid); done = fail = 0
    for a in [a for a in store.list_apps(uid) if a["status"] == "To apply" and not a["resume_file"]][:limit]:
        ok, msg = tailor_app(uid, a["id"], prefs, text); done += ok; fail += not ok
        if not ok and ("limit" in msg.lower() or "HTTP 4" in msg and "401" in msg): break
        time.sleep(5)
    return done, fail

def process_jobs(uid, found, prefs=None):
    prefs = prefs or store.load_prefs(uid); text = base_text(uid)
    kws, rtoks = [k.lower() for k in prefs["roles"] if k], _tok(text)
    seen = store.known_urls(uid); added = []; llm_ok = True
    ranked = sorted(({**j, "match": score(j, kws, rtoks)} for j in found if j["url"] and keep(j, prefs)), key=lambda j: -j["match"])
    for j in ranked:
        if len(added) >= prefs["max_per_run"]: break
        if j["url"] in seen or j["match"] < prefs["min_match"]: continue
        seen.add(j["url"])
        aid = store.add_app(uid, title=j["title"], company=j["company"], location=j["location"], mode=j["mode"],
                            salary=j["salary"], source=j["source"], url=j["url"], match=j["match"], status="To apply")
        store.save_job_text(uid, aid, j["description"]); added.append(j)
        if llm_ok:
            ok, msg = tailor_app(uid, aid, prefs, text)
            if not ok and "limit" in msg.lower(): llm_ok = False
            elif ok: time.sleep(5)  # stay under free-tier per-minute limits
        else:
            store.update_app(uid, aid, notes="Not tailored: AI free-tier limit reached; use 'Tailor' later")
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
            notify.send(uid, f"JobPilot: {len(added)} new jobs found", "\n".join(lines))
        return len(added)
    except Exception as e:
        log.exception("run failed"); notify.send(uid, "JobPilot run failed", str(e)[:300]); return None
    finally:
        RUNNING.discard(uid)
