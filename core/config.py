"""Server settings from jobpilot.config.json (repo root). Environment variables (upper-case) override the file."""
import json, os
from pathlib import Path

_FILE = Path(__file__).resolve().parent.parent / "jobpilot.config.json"
try: _CFG = json.loads(_FILE.read_text())
except Exception: _CFG = {}

def get(key, default=None):
    v = os.getenv(key.upper())
    return v if v is not None else _CFG.get(key, default)

def worker_mode():
    m = str(get("worker_mode", "agent")).lower()
    return m if m in ("agent", "server") else "agent"
