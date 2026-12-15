#!/usr/bin/env python3
"""JobPilot local agent: a tiny web server on 127.0.0.1:8765 that lets the JobPilot dashboard buttons start
local_worker.py on this computer. Leave it running. It only accepts requests from your JobPilot site AND
carrying your worker token, and it can only start the four fixed worker commands."""
import hmac, json, os, subprocess, sys, threading, time
import requests
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from config import HERE, load_config

PORT = 8765
CFG = load_config()
u = urlparse(CFG["url"]); ORIGIN = f"{u.scheme}://{u.netloc}"
STATE = {"running": None, "log": [], "last": None}
LOCK = threading.Lock()

def run_cmd(cmd, auto=False, bg=False, extra=()):
    with LOCK:
        if STATE["running"]: return False
        STATE.update(running=cmd, log=[f"Starting {cmd}..."])
    def go():
        args = [sys.executable, str(HERE / "local_worker.py"), cmd] + (["--auto-submit"] if auto else []) + list(extra)
        env = {**os.environ, "PYTHONUNBUFFERED": "1", "JP_HEADLESS": "1" if (bg and CFG.get("headless_background")) else "0", "JP_BG": "1" if bg else "0"}
        code = -1
        try:
            p = subprocess.Popen(args, cwd=HERE, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True)
            for line in p.stdout:
                STATE["log"] = (STATE["log"] + [line.rstrip()])[-60:]
            code = p.wait()
        except Exception as e:
            STATE["log"].append(f"Could not start worker: {e}")
        STATE["last"] = {"cmd": cmd, "ok": code == 0, "at": time.strftime("%H:%M:%S")}
        STATE["running"] = None
    threading.Thread(target=go, daemon=True).start()
    return True

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _cors(self):
        if self.headers.get("Origin") == ORIGIN:
            for k, v in (("Access-Control-Allow-Origin", ORIGIN), ("Vary", "Origin"),
                         ("Access-Control-Allow-Headers", "content-type, x-agent-token"),
                         ("Access-Control-Allow-Methods", "GET, POST, OPTIONS"),
                         ("Access-Control-Allow-Private-Network", "true")):
                self.send_header(k, v)
    def _send(self, code, obj):
        body = json.dumps(obj).encode(); self.send_response(code); self._cors()
        self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)
    def _ok(self):
        o = self.headers.get("Origin")
        if o and o != ORIGIN: self._send(403, {"error": "origin not allowed"}); return False
        if not hmac.compare_digest(self.headers.get("X-Agent-Token", ""), CFG["token"]):
            self._send(401, {"error": "bad token"}); return False
        return True
    def do_OPTIONS(self): self.send_response(204); self._cors(); self.end_headers()
    def do_GET(self):
        if self._ok() and self.path == "/status":
            self._send(200, {"ok": True, "running": STATE["running"], "log": STATE["log"][-15:], "last": STATE["last"]})
    def do_POST(self):
        if not self._ok(): return
        try: d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        except Exception: return self._send(400, {"error": "bad json"})
        if self.path != "/run" or d.get("cmd") not in ("apply", "refresh", "discover", "diagnose"):
            return self._send(400, {"error": "unknown command"})
        self._send(200 if run_cmd(d["cmd"], bool(d.get("auto"))) else 409, {"started": True})

STATE_FILE = HERE / "state.json"

def autopilot_loop():
    """Every 5 minutes: ask the server what Autopilot wants, and run it. Also acts as the 'agent is alive' heartbeat."""
    st = json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {}
    hdr = {"Authorization": f"Bearer {CFG['token']}"}
    while True:
        try:
            r = requests.get(CFG["url"] + "/api/autopilot", headers=hdr, timeout=90)
            if r.ok and r.json().get("enabled"):
                ap, now = r.json(), time.time(); due = lambda k, h: now - st.get(k, 0) >= h * 3600
                if ap["browser_sources"] and due("discover", ap["discover_hours"]) and run_cmd("discover", bg=True): st["discover"] = now
                elif due("apply", ap["apply_hours"]) and ap["applied_today"] < ap["max_per_day"] and run_cmd("apply", bg=True, extra=["--autopilot", "--limit", "5"]): st["apply"] = now
                elif ap.get("refresh_naukri") and "naukri" in ap["browser_sources"] and due("refresh", 24) and run_cmd("refresh", bg=True): st["refresh"] = now
                STATE_FILE.write_text(json.dumps(st))
        except Exception as e:
            STATE["log"] = (STATE["log"] + [f"Autopilot check failed: {type(e).__name__}"])[-60:]
        time.sleep(300)

if __name__ == "__main__":
    threading.Thread(target=autopilot_loop, daemon=True).start()
    print(f"JobPilot agent running for {ORIGIN}\nKeep this window open. Use the buttons on your JobPilot dashboard.")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
