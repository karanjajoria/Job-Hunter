import json, logging, os, re, secrets, threading, time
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
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.middleware.proxy_fix import ProxyFix
from core import config, jobs as J, latex, llm, notify, pipeline, serverworker, store

logging.basicConfig(level=logging.INFO)
ROOT = Path(__file__).parent
BROWSER_SITES = ("naukri.com", "indeed.", "linkedin.com")
app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)   # correct https links and client IPs behind Render's proxy
if str(config.get('latex_remote', False)).lower() in ('1', 'true'): os.environ['LATEX_REMOTE'] = '1'
MODE = config.worker_mode()   # 'agent' (local program) or 'server' (browser runs on this server)
app.config.update(SECRET_KEY=os.environ["SECRET_KEY"], MAX_CONTENT_LENGTH=5 * 1024 * 1024,
                  SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=bool(os.getenv("RENDER")), PERMANENT_SESSION_LIFETIME=timedelta(days=14))
store.restore()
store.seed_from_env()   # owner account + keys from environment variables (survives wiped storage)

# ---------- security & helpers ----------
@app.after_request
def headers(r):
    r.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "same-origin",
                      "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self' http://127.0.0.1:8765 http://localhost:8765"})
    return r

def csrf():
    if "csrf" not in session: session["csrf"] = secrets.token_urlsafe(24)
    return session["csrf"]
app.jinja_env.globals["csrf"] = csrf
app.jinja_env.filters["slug"] = lambda s: re.sub(r"[^A-Za-z0-9]+", "-", s or "")

@app.before_request
def load_user():
    g.user = store.user_by(id=session["uid"]) if "uid" in session else None
    if request.method == "POST" and not request.path.startswith("/api/"):
        if not secrets.compare_digest(request.form.get("csrf", ""), session.get("csrf", "x")):
            abort(400, "Invalid CSRF token")

def login_required(f):
    @wraps(f)
    def w(*a, **k):
        return f(*a, **k) if g.user else redirect(url_for("login"))
    return w

def done(msg, cat="ok", to=None, **extra):
    """Answer a form post. AJAX posts get JSON (shown as a toast where the user is); normal posts redirect with a flash."""
    if request.headers.get("X-Requested-With") == "fetch": return jsonify(msg=msg, cat=cat, **extra)
    flash(msg, cat); return redirect(to or request.referrer or url_for("dashboard"))

def api_auth(f):
    @wraps(f)
    def w(*a, **k):
        tok = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        u = next((u for u in store.users() if secrets.compare_digest(u["api_token"], tok)), None) if tok else None
        if not u: return jsonify(error="unauthorized"), 401
        g.user = u; p = store.load_prefs(u["id"]); now = datetime.utcnow()
        seen = datetime.fromisoformat(p["last_worker_seen"]) if p["last_worker_seen"] else datetime.min
        if now - seen > timedelta(minutes=10):   # avoid rewriting files on every poll
            p["last_worker_seen"] = now.isoformat(timespec="minutes"); p["offline_notified"] = False; store.save_prefs(u["id"], p)
        return f(*a, **k)
    return w

_attempts = {}
def throttled(bucket="login", limit=10):
    key = (bucket, request.remote_addr)
    n, t = _attempts.get(key, (0, time.time()))
    if time.time() - t > 600: n, t = 0, time.time()
    _attempts[key] = (n + 1, t); return n >= limit

def slug_name(t): return re.sub(r"[^A-Za-z0-9]+", "-", t or "")[:30].strip("-") or "job"

def lines(name): return [x.strip() for x in request.form.get(name, "").replace(",", "\n").splitlines() if x.strip()]

# ---------- auth ----------
@app.route("/healthz")
def healthz(): return "ok"

@app.route("/register", methods=["GET", "POST"])
def register():
    mode = os.getenv("REGISTRATION", "invite"); first = not store.users()
    if request.method == "POST":
        email, pw = request.form["email"].strip().lower(), request.form["password"]
        if not first and mode == "closed": flash("Registration is closed.", "error")
        elif not first and mode == "invite" and not secrets.compare_digest(request.form.get("invite", ""), os.getenv("INVITE_CODE", secrets.token_hex(8))):
            flash("Invalid invite code.", "error")
        elif "@" not in email or len(pw) < 10: flash("Use a valid email and a password of 10+ characters.", "error")
        elif store.user_by(email=email): flash("That email is already registered.", "error")
        else:
            u = store.add_user(email, pw, "admin" if first else "user")
            session.clear(); session["uid"] = u["id"]; session.permanent = True
            return redirect(url_for("profile"))
    return render_template("auth.html", register=True, first=first, mode=mode)

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        if throttled(): flash("Too many attempts. Try again in 10 minutes.", "error")
        else:
            u = store.verify(request.form["email"], request.form["password"])
            if u: session.clear(); session["uid"] = u["id"]; session.permanent = True; return redirect(url_for("dashboard"))
            flash("Incorrect email or password.", "error")
    return render_template("auth.html", register=False)

@app.route("/logout", methods=["POST"])
def logout(): session.clear(); return redirect(url_for("login"))

# ---------- password reset ----------
def _ser(): return URLSafeTimedSerializer(app.config["SECRET_KEY"], salt="pw-reset")
def reset_token(u): return _ser().dumps({"uid": u["id"], "h": u["pw_hash"][-12:]})   # tied to current hash: unusable after one reset

def user_from_token(tok):
    try: d = _ser().loads(tok, max_age=3600)
    except (BadSignature, SignatureExpired): return None
    u = store.user_by(id=d["uid"]); return u if u and u["pw_hash"][-12:] == d["h"] else None

def send_reset(u, link):
    body = f"Hi,\n\nSomeone (hopefully you) asked to reset your JobPilot password.\nOpen this link within 1 hour to choose a new one:\n\n{link}\n\nIf this wasn't you, ignore this message; your password stays the same."
    ok, _ = notify.send_mail(u["email"], "Reset your JobPilot password", body)
    if not ok: notify.send(u["id"], "Reset your JobPilot password", body)   # fallback: the user's own Telegram/email settings

@app.route("/forgot", methods=["GET", "POST"])
def forgot():
    if request.method == "POST":
        if throttled("forgot", 5): flash("Too many requests. Try again in 10 minutes.", "error")
        else:
            u = store.user_by(email=request.form.get("email", "").strip().lower())
            if u:
                link = url_for("reset", token=reset_token(u), _external=True)
                threading.Thread(target=send_reset, args=(u, link), daemon=True).start()   # thread: same response time either way
            flash("If that email is registered, a reset link is on its way (valid for 1 hour). Check spam, or ask the site owner for a link.", "ok")
            return redirect(url_for("login"))
    return render_template("forgot.html", mail=notify.mail_configured())

@app.route("/reset/<token>", methods=["GET", "POST"])
def reset(token):
    u = user_from_token(token)
    if not u: flash("That reset link is invalid or has expired. Request a new one.", "error"); return redirect(url_for("forgot"))
    if request.method == "POST":
        pw = request.form.get("password", "")
        if len(pw) < 10: flash("Use a password of 10+ characters.", "error")
        elif pw != request.form.get("confirm", ""): flash("The two passwords don't match.", "error")
        else: store.set_password(u["id"], pw); flash("Password changed. Sign in with your new password.", "ok"); return redirect(url_for("login"))
    return render_template("reset.html", email=u["email"])

@app.route("/settings/password", methods=["POST"])
@login_required
def change_password():
    f = request.form
    if not store.verify(g.user["email"], f.get("current", "")): return done("Current password is incorrect.", "error", to=url_for("settings"))
    if len(f.get("new", "")) < 10: return done("New password must be 10+ characters.", "error", to=url_for("settings"))
    if f["new"] != f.get("confirm", ""): return done("The new passwords don't match.", "error", to=url_for("settings"))
    store.set_password(g.user["id"], f["new"]); return done("Password changed.", to=url_for("settings"))

@app.route("/admin", methods=["GET", "POST"])
@login_required
def admin():
    if g.user["role"] != "admin": abort(403)
    link = None
    if request.method == "POST":
        u = store.user_by(id=request.form.get("uid", ""))
        if u: link = url_for("reset", token=reset_token(u), _external=True); flash(f"Reset link for {u['email']} created (valid 1 hour). Send it to them privately.", "ok")
    return render_template("admin.html", users=store.users(), link=link, mail=notify.mail_configured())

# ---------- dashboard ----------
def notify_ready(p, uid):
    n = p["notify"]; return bool((store.has_secret(uid, "telegram_token") and n["telegram_chat"]) or (n["smtp_host"] and n["email_to"] and store.has_secret(uid, "smtp_pass")))

def agent_online(p):
    try: return datetime.utcnow() - datetime.fromisoformat(p["last_worker_seen"]) < timedelta(hours=1)
    except Exception: return False

@app.route("/")
@login_required
def dashboard():
    uid = g.user["id"]; apps = store.list_apps(uid); c = Counter(a["status"] for a in apps); p = store.load_prefs(uid)
    today = datetime.utcnow().date(); days = [(today - timedelta(d)).isoformat() for d in range(13, -1, -1)]
    per = Counter(a["date"] for a in apps); mx = max([per[d] for d in days] + [1])
    checks = [("Upload your resume", bool(store.base_resume(uid)), "/profile"), ("Add job titles to search for", bool(p["roles"]), "/search"),
              ("Connect an AI model", store.has_secret(uid, "llm_key") or llm.is_local(p["llm"]), "/settings"),
              ("Set up notifications", notify_ready(p, uid), "/settings"), (("Server worker is ready", serverworker.ready()[0], "/help#server-worker-no-local-program") if MODE == "server" else ("Start the local agent on your computer", agent_online(p), "/help#local-agent"))]
    pending = sum(1 for a in apps if a["status"] == "To apply" and not a["resume_file"])
    return render_template("dashboard.html", apps=apps[::-1][:8], counts=c, total=len(apps), p=p, running=uid in pipeline.RUNNING,
                           bars=[(d[5:], per[d], int(per[d] / mx * 100)) for d in days], checks=checks, setup_done=all(x[1] for x in checks),
                           token=g.user["api_token"], pending=pending, today=store.applied_today(uid), agent_on=agent_online(p), mode=MODE,
                           ephemeral=bool(os.getenv("RENDER")) and os.getenv("STORAGE", "local") == "local", drive=store.drive_status())

@app.route("/run", methods=["POST"])
@login_required
def run_now():
    if g.user["id"] in pipeline.RUNNING: return done("A search is already running.", "error")
    threading.Thread(target=pipeline.run_for_user, args=(g.user["id"],), daemon=True).start()
    return done("Search started. New jobs appear in Jobs within a minute or two.")

# ---------- jobs ----------
@app.route("/jobs")
@login_required
def jobs():
    rows = store.list_apps(g.user["id"])[::-1]; st, q = request.args.get("status", ""), request.args.get("q", "").lower()
    if st: rows = [r for r in rows if r["status"] == st]
    if q: rows = [r for r in rows if q in (r["title"] + r["company"]).lower()]
    pending = sum(1 for a in store.list_apps(g.user["id"]) if a["status"] == "To apply" and not a["resume_file"])
    return render_template("jobs.html", rows=rows, statuses=store.STATUSES, st=st, q=q, pending=pending)

@app.route("/applications")
def old_apps(): return redirect(url_for("jobs"))
@app.route("/preferences")
def old_prefs(): return redirect(url_for("search"))
@app.route("/manual")
def old_manual(): return redirect(url_for("help"))

@app.route("/jobs/<aid>/status", methods=["POST"])
@login_required
def set_status(aid):
    s = request.form.get("status")
    if s in store.STATUSES: store.update_app(g.user["id"], aid, status=s); return done(f"Status set to {s}.", to=url_for("jobs"))
    return done("Unknown status.", "error")

@app.route("/jobs/<aid>/tailor", methods=["POST"])
@login_required
def tailor_job(aid):
    ok, msg = pipeline.tailor_app(g.user["id"], aid)
    return done(msg, "ok" if ok else "error", reload=ok)

@app.route("/jobs/tailor-all", methods=["POST"])
@login_required
def tailor_all():
    uid = g.user["id"]
    threading.Thread(target=pipeline.tailor_pending, args=(uid,), daemon=True).start()
    return done("Tailoring started for pending jobs (up to 10). Refresh in a minute.")

@app.route("/jobs/export.csv")
@login_required
def export_csv():
    pth = store.apps_path(g.user["id"]); return send_file(pth, as_attachment=True, download_name="jobs.csv") if pth.exists() else abort(404)

@app.route("/resume/<aid>")
@login_required
def resume_file(aid):
    a = store.get_app(g.user["id"], aid)
    if not a or not a["resume_file"]: abort(404)
    f = store.udir(g.user["id"]) / a["resume_file"]
    if request.args.get("fmt") == "tex": f = f.with_suffix(".tex")
    if not f.exists(): abort(404)
    return send_file(f, as_attachment=True, download_name=f"resume-{slug_name(a['company'])}-{aid}{f.suffix}")

# ---------- job search / profile / autopilot ----------
@app.route("/search", methods=["GET", "POST"])
@login_required
def search():
    uid = g.user["id"]; p = store.load_prefs(uid)
    if request.method == "POST":
        f = request.form
        p.update(roles=lines("roles"), exclude=lines("exclude"), locations=lines("locations"), modes=f.getlist("modes"),
                 greenhouse=lines("greenhouse"), lever=lines("lever"), ashby=lines("ashby"), workable=lines("workable"),
                 min_salary_lpa=float(f.get("min_salary_lpa") or 0), max_per_run=min(50, int(f.get("max_per_run") or 15)),
                 min_match=int(f.get("min_match") or 40), interval_hours=max(1, int(f.get("interval_hours") or 12)),
                 auto_run="auto_run" in f, adzuna="adzuna" in f, remotive="remotive" in f, remoteok="remoteok" in f,
                 browser_sources=f.getlist("browser_sources"))
        store.save_prefs(uid, p); return done("Job search settings saved.", to=url_for("search"))
    return render_template("search.html", p=p)

@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    uid = g.user["id"]; p = store.load_prefs(uid)
    if request.method == "POST":
        p["profile"] = {k: request.form.get("p_" + k, "").strip() for k in p["profile"]}; store.save_prefs(uid, p)
        up = request.files.get("resume")
        if up and up.filename:
            try: store.save_resume(uid, up)
            except ValueError as e: return done(str(e), "error", to=url_for("profile"))
        p = store.load_prefs(uid); p["latex_online"] = "latex_online" in request.form; store.save_prefs(uid, p)
        if "remove_template" in request.form: store.delete_template(uid)
        else:
            tf = request.files.get("latex_file"); text = (tf.read().decode("utf-8", "ignore") if tf and tf.filename else request.form.get("latex_template", "")).strip()
            if text and text != store.get_template(uid).strip():
                try: latex.check_template(text)
                except ValueError as e: return done(f"LaTeX template not saved: {e}", "error", to=url_for("profile"))
                store.save_template(uid, text + "\n")
        return done("Profile saved.", to=url_for("profile"))
    bp = store.base_resume(uid); n = len(pipeline.base_text(uid)) if bp else 0
    return render_template("profile.html", p=p, resume=bp, chars=n, template=store.get_template(uid), compiler=latex.compiler(p.get("latex_online", False)), local_compiler=latex.local_compiler(),
                           preview=(store.udir(uid) / "template_preview.pdf").exists())

@app.route("/profile/test-latex", methods=["POST"])
@login_required
def test_latex():
    uid = g.user["id"]; tpl = request.form.get("latex_template", "").strip() or store.get_template(uid)
    if not tpl: return done("Paste or upload your LaTeX template first.", "error")
    p = store.load_prefs(uid); p["latex_online"] = "latex_online" in request.form; store.save_prefs(uid, p)   # the box you ticked applies to this test
    try:
        latex.check_template(tpl); ok, pdf, msg = latex.compile_pdf(latex.normalize(tpl), remote=p["latex_online"])
    except ValueError as e: return done(str(e), "error")
    if msg == "no-compiler":
        return done("This server has no LaTeX compiler. Tick 'Compile PDFs online' just above this button, then press Test again. "
                    "(Your .tex files are still created either way, and you can compile them free on overleaf.com.)", "error")
    if not ok: return done("Could not make a PDF: " + msg[:350], "error")
    (store.udir(uid) / "template_preview.pdf").write_bytes(pdf)
    return done("Template compiles. Use 'Download preview PDF' to check how it looks.", reload=True)

@app.route("/profile/template-preview.pdf")
@login_required
def template_preview():
    f = store.udir(g.user["id"]) / "template_preview.pdf"; return send_file(f) if f.exists() else abort(404)

@app.route("/autopilot", methods=["GET", "POST"])
@login_required
def autopilot():
    uid = g.user["id"]; p = store.load_prefs(uid)
    if request.method == "POST":
        f = request.form; p["autopilot"] = {"enabled": "enabled" in f, "min_match": max(0, min(100, int(f.get("min_match") or 60))),
            "max_per_day": max(1, min(50, int(f.get("max_per_day") or 10))), "discover_hours": max(1, int(f.get("discover_hours") or 6)),
            "apply_hours": max(1, int(f.get("apply_hours") or 4)), "refresh_naukri": "refresh_naukri" in f}
        store.save_prefs(uid, p); return done("Autopilot " + ("ON" if p["autopilot"]["enabled"] else "OFF") + ". Settings saved.", to=url_for("autopilot"))
    return render_template("autopilot.html", p=p, today=store.applied_today(uid), agent_on=agent_online(p), mode=MODE)

# ---------- server worker (worker_mode = server) ----------
@app.route("/worker/status")
@login_required
def worker_status(): return jsonify(serverworker.status(g.user["id"])) if MODE == "server" else (jsonify(error="Server worker mode is off"), 404)

@app.route("/worker/run", methods=["POST"])
@login_required
def worker_run():
    cmd = request.form.get("cmd")
    if MODE != "server" or cmd not in ("apply", "refresh", "discover", "diagnose"): return jsonify(error="not available"), 400
    ok, why = serverworker.run(g.user["id"], cmd, auto=(cmd == "apply"), extra=["--limit", "5"] if cmd == "apply" else ())
    return jsonify(started=ok, error=why)

# ---------- settings ----------
SECRETS = {"llm_key": "AI API key", "telegram_token": "Telegram bot token", "smtp_pass": "SMTP password", "adzuna_id": "Adzuna app id", "adzuna_key": "Adzuna app key", "naukri_cookies": "Naukri login cookies"}

def apply_settings_form(uid):
    f = request.form; p = store.load_prefs(uid)
    p["llm"] = {"provider": f.get("provider", "groq"), "model": f.get("model", "").strip(), "base_url": f.get("base_url", "").strip()}
    chat = f.get("telegram_chat", "").strip()
    if chat.startswith("@") and chat[1:].lstrip("-").isdigit(): chat = chat[1:]
    p["notify"].update(telegram_chat=chat, email_to=f.get("email_to", "").strip(), smtp_host=f.get("smtp_host", "").strip(),
                       smtp_user=f.get("smtp_user", "").strip(), smtp_port=int(f.get("smtp_port") or 587))
    store.save_prefs(uid, p)
    for k in SECRETS:
        if k == "naukri_cookies": continue
        if f.get(k, "").strip(): store.set_secret(uid, k, "".join(f[k].split()))   # strip stray spaces/newlines from pasted keys
    return p

@app.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    uid = g.user["id"]
    if request.method == "POST":
        p = apply_settings_form(uid)
        if "rotate" in request.form: store.rotate_token(uid)
        raw = request.form.get("naukri_cookies", "").strip()
        if raw:
            try:
                data = json.loads(raw); assert isinstance(data, list) and len(raw) < 60000 and all("name" in c and "domain" in c for c in data)
                store.set_secret(uid, "naukri_cookies", raw)
            except Exception: return done("The cookies must be the JSON list exported by Cookie-Editor (each item needs name and domain). Nothing saved for cookies.", "error", to=url_for("settings"))
        if "clear_cookies" in request.form: store.set_secret(uid, "naukri_cookies", "")
        if p["notify"]["telegram_chat"] and not notify.valid_chat(p["notify"]["telegram_chat"]):
            return done("Saved, but the Telegram chat ID looks wrong. It should be a number like 123456789. Use 'Find my Telegram chat ID'.", "error", to=url_for("settings"))
        return done("Settings saved.", to=url_for("settings"))
    p = store.load_prefs(uid)
    return render_template("settings.html", p=p, have={k: store.has_secret(uid, k) for k in SECRETS}, token=store.user_by(id=uid)["api_token"], storage=os.getenv("STORAGE", "local"), drive=store.drive_status())

@app.route("/settings/test-drive", methods=["POST"])
@login_required
def test_drive():
    if g.user["role"] != "admin": abort(403)
    ok, msg = store.drive_test(); return done(msg, "ok" if ok else "error")

@app.route("/settings/backup-drive", methods=["POST"])
@login_required
def backup_drive():
    if g.user["role"] != "admin": abort(403)
    def go():
        n, bad, err = store.push_all(); logging.info("Drive backup: %s uploaded, %s failed %s", n, bad, err)
    threading.Thread(target=go, daemon=True).start()
    return done("Backup started. Check the storage status on the Dashboard in a minute.")

@app.route("/settings/list-models", methods=["POST"])
@login_required
def list_models():
    uid = g.user["id"]; p = apply_settings_form(uid)
    try:
        ids = llm.list_models(p["llm"], store.get_secret(uid, "llm_key"))
        return done(f"Found {len(ids)} models for your key. Click the Model box and pick one.", models=ids) if ids else done("The provider returned no models.", "error")
    except Exception as e: return done(f"Could not list models: {e}", "error")

@app.route("/settings/test-llm", methods=["POST"])
@login_required
def test_llm():
    uid = g.user["id"]; p = apply_settings_form(uid)
    try:
        key = store.get_secret(uid, "llm_key")
        if not key and not llm.is_local(p["llm"]): return done("No AI key saved yet. Paste your key above first.", "error")
        before = p["llm"]["model"]
        out = pipeline._complete(uid, p, key, "Reply with exactly one word.", "Say OK.", max_tokens=300, retries=1)
        note = f" (Your model {before} was retired, so I switched to {p['llm']['model']} and saved it.)" if p["llm"]["model"] != before else ""
        return done(f"AI model works ({p['llm']['provider']} / {p['llm']['model']}).{note} Reply: {out.strip()[:30]}")
    except Exception as e: return done(f"AI test failed: {e}", "error")

@app.route("/settings/test-notify", methods=["POST"])
@login_required
def test_notify():
    uid = g.user["id"]; apply_settings_form(uid)
    ok, msg = notify.summarize(notify.send(uid, "JobPilot test", "If you can read this, notifications work."))
    return done(("Test sent. " if ok else "Notification problem. ") + msg, "ok" if ok else "error")

@app.route("/settings/telegram-detect", methods=["POST"])
@login_required
def tg_detect():
    uid = g.user["id"]; apply_settings_form(uid); ok, val = notify.telegram_detect(uid)
    if ok:
        p = store.load_prefs(uid); p["notify"]["telegram_chat"] = val; store.save_prefs(uid, p)
        return done(f"Found your chat ID ({val}) and saved it. Now press 'Send test notification'.", reload=True)
    return done(val, "error")

@app.route("/help")
@login_required
def help():
    html = markdown.markdown((ROOT / "USER_GUIDE.md").read_text(), extensions=["fenced_code", "tables", "toc"])
    return render_template("help.html", html=html)

# ---------- agent / cloud-worker API (Bearer token) ----------
@app.route("/api/profile")
@api_auth
def api_profile():
    p = store.load_prefs(g.user["id"])
    return jsonify(profile=p["profile"], roles=p["roles"], locations=p["locations"], browser_sources=p["browser_sources"])

@app.route("/api/autopilot")
@api_auth
def api_autopilot():
    p = store.load_prefs(g.user["id"]); ap = p["autopilot"]
    return jsonify(**ap, applied_today=store.applied_today(g.user["id"]), browser_sources=p["browser_sources"])

@app.route("/api/queue")
@api_auth
def api_queue():
    uid = g.user["id"]; a = request.args; limit = min(25, int(a.get("limit", 10))); mm = int(a.get("min_match", 0)); claim = a.get("autopilot") == "1"
    if claim:
        ap = store.load_prefs(uid)["autopilot"]
        if not ap["enabled"]: return jsonify([])
        inflight = sum(1 for r in store.list_apps(uid) if r["status"] == "Applying")   # claimed but not finished
        limit = min(limit, max(0, ap["max_per_day"] - store.applied_today(uid) - inflight)); mm = max(mm, ap["min_match"])
    rows = [r for r in store.list_apps(uid) if r["status"] == "To apply" and int(r["match"] or 0) >= mm]
    if a.get("only") == "career": rows = [r for r in rows if not any(d in r["url"] for d in BROWSER_SITES)]
    rows = sorted(rows, key=lambda r: -int(r["match"] or 0))[:limit]
    if claim:  # claim so two workers never apply to the same job
        for r in rows: store.update_app(uid, r["id"], status="Applying", notes="claimed:" + datetime.utcnow().isoformat(timespec="minutes"))
    return jsonify(rows)

@app.route("/api/resume/<aid>")
@api_auth
def api_resume(aid):
    uid = g.user["id"]
    if aid == "base": p = store.base_resume(uid); return send_file(p) if p else abort(404)
    a = store.get_app(uid, aid); f = (store.udir(uid) / a["resume_file"]) if a and a["resume_file"] else store.base_resume(uid)
    if f and f.suffix == ".tex": f = store.base_resume(uid)   # sites can't take .tex; fall back to the original resume
    return send_file(f) if f and f.exists() else abort(404)

@app.route("/api/result", methods=["POST"])
@api_auth
def api_result():
    d = request.get_json(force=True); uid = g.user["id"]
    if d.get("status") not in store.STATUSES: return jsonify(error="bad status"), 400
    if store.update_app(uid, str(d.get("id")), status=d["status"], notes=str(d.get("notes", ""))[:200]):
        a = store.get_app(uid, str(d["id"]))
        if d["status"] in ("Applied", "Failed"): notify.send(uid, f"{d['status']}: {a['title']} @ {a['company']}", f"{a['url']}\n{a['notes']}")
        return jsonify(ok=True)
    return jsonify(error="not found"), 404

@app.route("/api/ingest", methods=["POST"])
@api_auth
def api_ingest():
    items = request.get_json(force=True).get("jobs", [])[:150]
    clean = [{"title": str(j.get("title", ""))[:200], "company": str(j.get("company", ""))[:100], "location": str(j.get("location", ""))[:100],
              "url": str(j.get("url", ""))[:500], "description": str(j.get("description", ""))[:6000], "source": str(j.get("source", "Worker"))[:30],
              "salary": str(j.get("salary", ""))[:40],
              "mode": j.get("mode") if j.get("mode") in ("remote", "hybrid", "onsite") else J._mode(f"{j.get('location', '')} {str(j.get('description', ''))[:500]}")} for j in items]
    threading.Thread(target=pipeline.process_jobs, args=(g.user["id"], clean), daemon=True).start()  # tailoring is slow: do it in background
    return jsonify(accepted=len(clean))

@app.route("/api/heartbeat", methods=["POST"])
@api_auth
def api_heartbeat():
    p = store.load_prefs(g.user["id"])
    if (request.get_json(force=True) or {}).get("naukri_refreshed"): p["last_naukri_refresh"] = datetime.utcnow().isoformat(timespec="minutes")
    store.save_prefs(g.user["id"], p); return jsonify(ok=True)

# ---------- background jobs ----------
def tick():
    for u in store.users():
        uid = u["id"]
        try:
            p = store.load_prefs(uid); now = datetime.utcnow()
            for a in store.list_apps(uid):   # release jobs claimed by a worker that never reported back
                if a["status"] == "Applying" and a["notes"].startswith("claimed:") and now - datetime.fromisoformat(a["notes"][8:]) > timedelta(hours=2):
                    store.update_app(uid, a["id"], status="To apply", notes="Released after 2h without a result")
            if MODE == "server": serverworker.autopilot_step(uid)
            last = datetime.fromisoformat(p["last_run"]) if p["last_run"] else datetime.min
            if p["auto_run"] and p["roles"] and now - last >= timedelta(hours=p["interval_hours"]): pipeline.run_for_user(uid)
            if p["autopilot"]["enabled"] and not p["offline_notified"] and p["last_worker_seen"] and now - datetime.fromisoformat(p["last_worker_seen"]) > timedelta(hours=36):
                notify.send(uid, "JobPilot autopilot is paused", "Your local agent hasn't checked in for 36 hours. Is the computer on and start_agent running?")
                p = store.load_prefs(uid); p["offline_notified"] = True; store.save_prefs(uid, p)
        except Exception: logging.exception("tick failed")

def keepalive():
    url = os.getenv("RENDER_EXTERNAL_URL")
    if url:
        try: requests.get(url + "/healthz", timeout=15)
        except Exception: pass

if os.getenv("DISABLE_SCHEDULER") != "1":
    sched = BackgroundScheduler(daemon=True)
    sched.add_job(tick, "interval", minutes=10, next_run_time=datetime.utcnow() + timedelta(seconds=60))
    sched.add_job(keepalive, "interval", minutes=10)
    sched.start()

if __name__ == "__main__": app.run(debug=False, port=int(os.getenv("PORT", 5000)))
