#!/usr/bin/env python3
"""JobPilot local agent: a tiny web server on 127.0.0.1:8765 that lets the JobPilot dashboard buttons start
local_worker.py on this computer. Leave it running. It only accepts requests from your JobPilot site AND
carrying your worker token, and it can only start the three fixed worker commands."""
import hmac, json, os, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from config import HERE, load_config

PORT = 8765
CFG = load_config()
u = urlparse(CFG["url"]); ORIGIN = f"{u.scheme}://{u.netloc}"
STATE = {"running": None, "log": [], "last": None}
LOCK = threading.Lock()

def run_cmd(cmd, auto=False, headless=False):
    with LOCK:
        if STATE["running"]: return False
        STATE.update(running=cmd, log=[f"Starting {cmd}..."])
    def go():
        args = [sys.executable, str(HERE / "local_worker.py"), cmd] + (["--auto-submit"] if auto else [])
        env = {**os.environ, "PYTHONUNBUFFERED": "1", "JP_HEADLESS": "1" if headless else "0"}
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
        if self.path != "/run" or d.get("cmd") not in ("apply", "refresh", "discover"):
            return self._send(400, {"error": "unknown command"})
        self._send(200 if run_cmd(d["cmd"], bool(d.get("auto"))) else 409, {"started": True})

def scheduler():
    """Safe background tasks only (no submissions): daily Naukri refresh, periodic Naukri discovery."""
    sch = CFG["schedule"]; now = time.time()
    last = {c: now - sch.get(k, 0) * 3600 + 300 for c, k in (("refresh", "refresh_hours"), ("discover", "discover_hours"))}
    while True:
        for cmd, key in (("refresh", "refresh_hours"), ("discover", "discover_hours")):
            h = sch.get(key, 0)
            if h and time.time() - last[cmd] >= h * 3600 and run_cmd(cmd, headless=True): last[cmd] = time.time()
        time.sleep(60)

if __name__ == "__main__":
    threading.Thread(target=scheduler, daemon=True).start()
    print(f"JobPilot agent running for {ORIGIN}\nKeep this window open. Use the buttons on your JobPilot dashboard.")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
