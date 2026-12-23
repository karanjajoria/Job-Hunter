"""Runs the browser worker on the server itself (no local agent). Needs Playwright + Chromium (Docker deployment)."""
import importlib.util, json, logging, os, subprocess, sys, tempfile, threading, time
from pathlib import Path
from . import store

log = logging.getLogger("jobpilot")
ROOT = Path(__file__).resolve().parent.parent
LOCK, SEM, STATE = threading.Lock(), threading.Semaphore(1), {}   # one browser at a time: free servers have little RAM

def ready():
    """(ok, reason)"""
    if importlib.util.find_spec("playwright") is None:
        return False, "Server worker needs the Docker deployment (Playwright and Chromium). See INSTALL.md, Option B."
    root = Path(os.getenv("PLAYWRIGHT_BROWSERS_PATH") or Path.home() / ".cache" / "ms-playwright")
    if not any(root.glob("chromium*")): return False, "Chromium is not installed on the server. Use the Docker deployment (INSTALL.md, Option B)."
    return True, ""

def status(uid):
    st = STATE.get(uid, {"running": None, "log": [], "last": None}); ok, why = ready()
    return {"ok": True, "running": st["running"], "log": st["log"][-15:], "last": st["last"], "unavailable": "" if ok else why}

def run(uid, cmd, auto=False, extra=()):
    ok, why = ready()
    if not ok: return False, why
    st = STATE.setdefault(uid, {"running": None, "log": [], "last": None})
    with LOCK:
        if st["running"] or not SEM.acquire(blocking=False): return False, "The server worker is busy with another task."
        st.update(running=cmd, log=[f"Starting {cmd} on the server..."])
    def go():
        code, cookie_file = -1, None
        try:
            user = store.user_by(id=uid); d = store.udir(uid)
            env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "PLAYWRIGHT_BROWSERS_PATH", "TZ")}
            env.update(JOBPILOT_URL=f"http://127.0.0.1:{os.getenv('PORT', '10000')}", JOBPILOT_TOKEN=user["api_token"],
                       JP_HEADLESS="1", JP_BG="1", JP_SERVER="1", JP_PROFILE_DIR=str(d / "browser_profile"), PYTHONUNBUFFERED="1")
            ck = store.get_secret(uid, "naukri_cookies")
            if ck:
                cookie_file = d / "cookies.tmp.json"; cookie_file.write_text(ck); os.chmod(cookie_file, 0o600); env["JP_COOKIES"] = str(cookie_file)
            args = [sys.executable, str(ROOT / "worker" / "local_worker.py"), cmd] + (["--auto-submit"] if auto else []) + list(extra)
            p = subprocess.Popen(args, cwd=ROOT / "worker", env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for line in p.stdout: st["log"] = (st["log"] + [line.rstrip()])[-60:]
            code = p.wait()
        except Exception as e: st["log"].append(f"Could not start: {type(e).__name__}")
        finally:
            if cookie_file: cookie_file.unlink(missing_ok=True)
            st["last"] = {"cmd": cmd, "ok": code == 0, "at": time.strftime("%H:%M:%S")}; st["running"] = None; SEM.release()
    threading.Thread(target=go, daemon=True).start(); return True, ""

def autopilot_step(uid):
    """Called every few minutes for each user when worker_mode=server. Mirrors what the local agent does."""
    p = store.load_prefs(uid); ap = p["autopilot"]
    if not ap["enabled"] or not ready()[0]: return
    st, now = p.get("server_state", {}), time.time(); due = lambda k, h: now - st.get(k, 0) >= h * 3600
    started = None
    if p["browser_sources"] and due("discover", ap["discover_hours"]) and run(uid, "discover")[0]: started = "discover"
    elif due("apply", ap["apply_hours"]) and store.applied_today(uid) < ap["max_per_day"] and run(uid, "apply", extra=["--autopilot", "--limit", "5"])[0]: started = "apply"
    elif ap.get("refresh_naukri") and "naukri" in p["browser_sources"] and due("refresh", 24) and run(uid, "refresh")[0]: started = "refresh"
    if started:
        p = store.load_prefs(uid); p.setdefault("server_state", {})[started] = now; store.save_prefs(uid, p)
