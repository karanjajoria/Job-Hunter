"""Shared config for the worker and agent: env vars first, then worker/config.json (created on first run)."""
import json, os, sys
from pathlib import Path

HERE = Path(__file__).parent
CFG = HERE / "config.json"

def load_config(interactive=True):
    c = json.loads(CFG.read_text()) if CFG.exists() else {}
    url = os.environ.get("JOBPILOT_URL") or c.get("url")
    tok = os.environ.get("JOBPILOT_TOKEN") or c.get("token")
    if (not url or not tok) and interactive and sys.stdin.isatty():
        print("First-time setup (saved to worker/config.json on this computer only).")
        url = input("Your JobPilot address, e.g. https://jobpilot-xxxx.onrender.com : ").strip()
        tok = input("Worker token (JobPilot > Settings > Local worker token): ").strip()
        CFG.write_text(json.dumps({"url": url.rstrip("/"), "token": tok}, indent=2))
    if not url or not tok:
        sys.exit("Missing config: run start_agent once, or create worker/config.json with url and token.")
    c.update(url=url.rstrip("/"), token=tok)
    c.setdefault("schedule", {"refresh_hours": 24, "discover_hours": 12})
    return c
