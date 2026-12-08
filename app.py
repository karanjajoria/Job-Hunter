import io, logging, os, secrets, threading, time
from collections import Counter
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path

import markdown, requests
from apscheduler.schedulers.background import BackgroundScheduler
from flask import (Flask, abort, flash, g, jsonify, redirect, render_template, request,
                   send_file, session, url_for)

if not os.getenv("SECRET_KEY"):
    raise SystemExit("SECRET_KEY env var is required (any long random string).")
from core import notify, pipeline, store

logging.basicConfig(level=logging.INFO)
ROOT = Path(__file__).parent
app = Flask(__name__)
app.config.update(SECRET_KEY=os.environ["SECRET_KEY"], MAX_CONTENT_LENGTH=5 * 1024 * 1024,
                  SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=bool(os.getenv("RENDER")),
                  PERMANENT_SESSION_LIFETIME=timedelta(days=14))
store.restore()

# ---------- security ----------
@app.after_request
def headers(r):
    r.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                      "Referrer-Policy": "same-origin",
                      "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self' http://127.0.0.1:8765 http://localhost:8765"})
    return r

def csrf():
    if "csrf" not in session: session["csrf"] = secrets.token_urlsafe(24)
    return session["csrf"]
app.jinja_env.globals["csrf"] = csrf

@app.before_request
def load_user():
    g.user = store.user_by(id=session["uid"]) if "uid" in session else None
    if request.method == "POST" and not request.path.startswith("/api/"):
        if not secrets.compare_digest(request.form.get("csrf", ""), session.get("csrf", "x")):
            abort(400, "Invalid CSRF token")

def login_required(f):
    @wraps(f)
    def w(*a, **k):
        if not g.user: return redirect(url_for("login"))
        return f(*a, **k)
    return w

def api_auth(f):
    @wraps(f)
    def w(*a, **k):
        tok = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        u = next((u for u in store.users() if secrets.compare_digest(u["api_token"], tok)), None) if tok else None
        if not u: return jsonify(error="unauthorized"), 401
        g.user = u
        p = store.load_prefs(u["id"]); p["last_worker_seen"] = datetime.utcnow().isoformat(timespec="minutes")
        store.save_prefs(u["id"], p)
        return f(*a, **k)
    return w

_attempts = {}
def throttled():
    ip = request.headers.get("X-Forwarded-For", request.remote_addr).split(",")[0]
    n, t = _attempts.get(ip, (0, time.time()))
    if time.time() - t > 600: n, t = 0, time.time()
    _attempts[ip] = (n + 1, t)
    return n >= 10

# ---------- auth ----------
@app.route("/healthz")
def healthz(): return "ok"

@app.route("/register", methods=["GET", "POST"])
def register():
    mode = os.getenv("REGISTRATION", "invite")  # open | invite | closed
    first = not store.users()
    if request.method == "POST":
        email, pw = request.form["email"].strip().lower(), request.form["password"]
        if not first and mode == "closed": flash("Registration is closed.", "error")
        elif not first and mode == "invite" and not secrets.compare_digest(
                request.form.get("invite", ""), os.getenv("INVITE_CODE", secrets.token_hex(8))):
            flash("Invalid invite code.", "error")
        elif "@" not in email or len(pw) < 10: flash("Use a valid email and a password of 10+ characters.", "error")
        elif store.user_by(email=email): flash("That email is already registered.", "error")
        else:
            u = store.add_user(email, pw, "admin" if first else "user")
            session.clear(); session["uid"] = u["id"]; session.permanent = True
            return redirect(url_for("preferences"))
    return render_template("auth.html", register=True, first=first, mode=mode)

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        if throttled(): flash("Too many attempts. Try again in 10 minutes.", "error")
        else:
            u = store.verify(request.form["email"], request.form["password"])
            if u:
                session.clear(); session["uid"] = u["id"]; session.permanent = True
                return redirect(url_for("dashboard"))
            flash("Incorrect email or password.", "error")
    return render_template("auth.html", register=False)

@app.route("/logout", methods=["POST"])
def logout(): session.clear(); return redirect(url_for("login"))

# ---------- dashboard ----------
@app.route("/")
@login_required
def dashboard():
    uid = g.user["id"]; apps = store.list_apps(uid); c = Counter(a["status"] for a in apps)
    today = datetime.utcnow().date()
    days = [(today - timedelta(d)).isoformat() for d in range(13, -1, -1)]
    per = Counter(a["date"] for a in apps); mx = max([per[d] for d in days] + [1])
    bars = [(d[5:], per[d], int(per[d] / mx * 100)) for d in days]
    return render_template("dashboard.html", apps=apps[::-1][:8], counts=c, total=len(apps), bars=bars,
                           prefs=store.load_prefs(uid), running=uid in pipeline.RUNNING,
                           has_resume=bool(store.base_resume(uid)), token=g.user["api_token"])

@app.route("/run", methods=["POST"])
@login_required
def run_now():
    threading.Thread(target=pipeline.run_for_user, args=(g.user["id"],), daemon=True).start()
    flash("Search started. New jobs appear in Applications within a minute or two.", "ok")
    return redirect(url_for("dashboard"))

@app.route("/applications")
@login_required
def applications():
    rows = store.list_apps(g.user["id"])[::-1]
    st, q = request.args.get("status", ""), request.args.get("q", "").lower()
    if st: rows = [r for r in rows if r["status"] == st]
    if q: rows = [r for r in rows if q in (r["title"] + r["company"]).lower()]
    return render_template("applications.html", rows=rows, statuses=store.STATUSES, st=st, q=q)

@app.route("/applications/<aid>/status", methods=["POST"])
@login_required
def set_status(aid):
    s = request.form.get("status")
    if s in store.STATUSES: store.update_app(g.user["id"], aid, status=s)
    return redirect(request.referrer or url_for("applications"))

@app.route("/applications/export.csv")
@login_required
def export_csv(): return send_file(store.apps_path(g.user["id"]), as_attachment=True, download_name="applications.csv") \
    if store.apps_path(g.user["id"]).exists() else abort(404)

@app.route("/resume/<aid>")
@login_required
def resume_file(aid):
    a = store.get_app(g.user["id"], aid)
    if not a or not a["resume_file"]: abort(404)
    return send_file(store.udir(g.user["id"]) / a["resume_file"], as_attachment=True,
                     download_name=f"resume-{a['company']}-{aid}.docx")

# ---------- preferences & settings ----------
def lines(name): return [x.strip() for x in request.form.get(name, "").replace(",", "\n").splitlines() if x.strip()]

@app.route("/preferences", methods=["GET", "POST"])
@login_required
def preferences():
    uid = g.user["id"]; p = store.load_prefs(uid)
    if request.method == "POST":
        f = request.form
        p.update(roles=lines("roles"), exclude=lines("exclude"), locations=lines("locations"),
                 modes=f.getlist("modes"), greenhouse=lines("greenhouse"), lever=lines("lever"),
                 min_salary_lpa=float(f.get("min_salary_lpa") or 0), max_per_run=min(50, int(f.get("max_per_run") or 15)),
                 min_match=int(f.get("min_match") or 40), interval_hours=max(1, int(f.get("interval_hours") or 12)),
                 auto_run="auto_run" in f, adzuna="adzuna" in f, remotive="remotive" in f)
        p["profile"] = {k: f.get("p_" + k, "").strip() for k in p["profile"]}
        store.save_prefs(uid, p)
        up = request.files.get("resume")
        if up and up.filename:
            try: store.save_resume(uid, up)
            except ValueError as e: flash(str(e), "error"); return redirect(url_for("preferences"))
        flash("Preferences saved.", "ok"); return redirect(url_for("preferences"))
    return render_template("preferences.html", p=p, resume=store.base_resume(uid))

SECRETS = {"llm_key": "LLM API key", "telegram_token": "Telegram bot token", "smtp_pass": "SMTP password",
           "adzuna_id": "Adzuna app id", "adzuna_key": "Adzuna app key"}

@app.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    uid = g.user["id"]; p = store.load_prefs(uid)
    if request.method == "POST":
        f = request.form
        p["llm"] = {"provider": f.get("provider", "anthropic"), "model": f.get("model", "").strip(),
                    "base_url": f.get("base_url", "").strip()}
        n = p["notify"]; n.update(telegram_chat=f.get("telegram_chat", "").strip(), email_to=f.get("email_to", "").strip(),
                                   smtp_host=f.get("smtp_host", "").strip(), smtp_user=f.get("smtp_user", "").strip(),
                                   smtp_port=int(f.get("smtp_port") or 587))
        store.save_prefs(uid, p)
        for k in SECRETS:
            if f.get(k, "").strip(): store.set_secret(uid, k, f[k].strip())
        if "rotate" in f: store.rotate_token(uid)
        flash("Settings saved.", "ok")
        if "test" in f:
            used = notify.send(uid, "JobPilot test", "Notifications are working.")
            flash(f"Test sent via: {', '.join(used)}" if used else "No notification channel is configured.", "ok" if used else "error")
        return redirect(url_for("settings"))
    return render_template("settings.html", p=p, have={k: store.has_secret(uid, k) for k in SECRETS},
                           token=store.user_by(id=uid)["api_token"], storage=os.getenv("STORAGE", "local"))

@app.route("/manual")
@login_required
def manual():
    html = markdown.markdown((ROOT / "USER_GUIDE.md").read_text(), extensions=["fenced_code", "tables", "toc"])
    return render_template("manual.html", html=html)

# ---------- worker API (Bearer token) ----------
@app.route("/api/profile")
@api_auth
def api_profile():
    p = store.load_prefs(g.user["id"]); return jsonify(profile=p["profile"], roles=p["roles"], locations=p["locations"])

@app.route("/api/queue")
@api_auth
def api_queue():
    return jsonify([a for a in store.list_apps(g.user["id"]) if a["status"] == "Ready"][:25])

@app.route("/api/resume/<aid>")
@api_auth
def api_resume(aid):
    uid = g.user["id"]
    if aid == "base":
        p = store.base_resume(uid); return send_file(p) if p else abort(404)
    a = store.get_app(uid, aid)
    f = (store.udir(uid) / a["resume_file"]) if a and a["resume_file"] else store.base_resume(uid)
    return send_file(f) if f and f.exists() else abort(404)

@app.route("/api/result", methods=["POST"])
@api_auth
def api_result():
    d = request.get_json(force=True); uid = g.user["id"]
    if d.get("status") not in store.STATUSES: return jsonify(error="bad status"), 400
    if store.update_app(uid, str(d.get("id")), status=d["status"], notes=str(d.get("notes", ""))[:200]):
        a = store.get_app(uid, str(d["id"]))
        notify.send(uid, f"{d['status']}: {a['title']} @ {a['company']}", a["url"])
        return jsonify(ok=True)
    return jsonify(error="not found"), 404

@app.route("/api/ingest", methods=["POST"])
@api_auth
def api_ingest():
    """Worker posts jobs it discovered (e.g. Naukri search results scraped from the user's own browser)."""
    items = request.get_json(force=True).get("jobs", [])[:100]
    clean = [{"title": str(j.get("title", ""))[:200], "company": str(j.get("company", ""))[:100],
              "location": str(j.get("location", ""))[:100], "url": str(j.get("url", ""))[:500],
              "description": str(j.get("description", ""))[:6000], "source": str(j.get("source", "Worker"))[:30],
              "salary": str(j.get("salary", ""))[:40], "mode": j.get("mode") if j.get("mode") in ("remote", "hybrid", "onsite") else "onsite"}
             for j in items]
    return jsonify(added=len(pipeline.process_jobs(g.user["id"], clean)))

@app.route("/api/heartbeat", methods=["POST"])
@api_auth
def api_heartbeat():
    p = store.load_prefs(g.user["id"])
    if (request.get_json(force=True) or {}).get("naukri_refreshed"):
        p["last_naukri_refresh"] = datetime.utcnow().isoformat(timespec="minutes")
    store.save_prefs(g.user["id"], p); return jsonify(ok=True)

# ---------- background jobs ----------
def tick():
    for u in store.users():
        try:
            p = store.load_prefs(u["id"])
            last = datetime.fromisoformat(p["last_run"]) if p["last_run"] else datetime.min
            if p["auto_run"] and p["roles"] and datetime.utcnow() - last >= timedelta(hours=p["interval_hours"]):
                pipeline.run_for_user(u["id"])
        except Exception: logging.exception("tick failed")

def keepalive():
    url = os.getenv("RENDER_EXTERNAL_URL")
    if url:
        try: requests.get(url + "/healthz", timeout=15)
        except Exception: pass

if os.getenv("DISABLE_SCHEDULER") != "1":
    sched = BackgroundScheduler(daemon=True)
    sched.add_job(tick, "interval", minutes=15, next_run_time=datetime.utcnow() + timedelta(seconds=60))
    sched.add_job(keepalive, "interval", minutes=10)  # Render free sleeps after 15 min without traffic
    sched.start()

if __name__ == "__main__":
    app.run(debug=False, port=int(os.getenv("PORT", 5000)))
