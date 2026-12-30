"""Storage: per-user CSV/JSON files, encrypted secrets, optional Google Drive mirror."""
import base64, csv, hashlib, json, logging, os, secrets, threading, uuid
from datetime import datetime
from pathlib import Path
from cryptography.fernet import Fernet
from werkzeug.security import check_password_hash, generate_password_hash

log = logging.getLogger("jobpilot")
DATA = Path(os.getenv("DATA_DIR", "data")); DATA.mkdir(parents=True, exist_ok=True)
LOCK = threading.RLock()
APP_FIELDS = ["id", "date", "title", "company", "location", "mode", "salary", "source",
              "url", "match", "status", "resume_file", "notes", "applied_on"]
USER_FIELDS = ["id", "email", "pw_hash", "role", "api_token", "created"]
STATUSES = ["To apply", "Applying", "Applied", "Interview", "Offer", "Rejected", "Skipped", "Failed"]

DEFAULT_PREFS = {
    "roles": [], "exclude": [], "locations": [], "modes": ["remote", "hybrid", "onsite"],
    "min_salary_lpa": 0, "max_per_run": 15, "min_match": 40, "interval_hours": 12,
    "auto_run": True, "greenhouse": [], "lever": [], "ashby": [], "workable": [], "adzuna": True, "remotive": True,
    "remoteok": True, "browser_sources": ["naukri"], "offline_notified": False, "latex_online": False, "server_state": {},
    "autopilot": {"enabled": False, "min_match": 60, "max_per_day": 10, "discover_hours": 6, "apply_hours": 4, "refresh_naukri": True},
    "last_run": "", "last_naukri_refresh": "", "last_worker_seen": "",
    "profile": {"full_name": "", "email": "", "phone": "", "city": "", "linkedin": "",
                "github": "", "website": "", "current_ctc": "", "expected_ctc": "",
                "notice_period": "", "years_exp": ""},
    "llm": {"provider": "groq", "model": "llama-3.3-70b-versatile", "base_url": ""},
    "notify": {"telegram_chat": "", "email_to": "", "smtp_host": "", "smtp_port": 587, "smtp_user": ""},
}


# ---------- encryption ----------
def _fernet():
    key = hashlib.sha256(os.environ["SECRET_KEY"].encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


# ---------- Google Drive mirror (optional) ----------
class Drive:
    def __init__(self):
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        creds = Credentials(None, refresh_token=os.environ["GOOGLE_REFRESH_TOKEN"],
                            client_id=os.environ["GOOGLE_CLIENT_ID"],
                            client_secret=os.environ["GOOGLE_CLIENT_SECRET"],
                            token_uri="https://oauth2.googleapis.com/token",
                            scopes=["https://www.googleapis.com/auth/drive.file"])
        self.svc = build("drive", "v3", credentials=creds, cache_discovery=False)
        q = "name='JobPilot' and mimeType='application/vnd.google-apps.folder' and trashed=false"
        # oldest folder first: if an earlier attempt left extra empty folders, keep using the original one that holds the data
        f = self.svc.files().list(q=q, orderBy="createdTime", fields="files(id)").execute()["files"]
        self.folder = f[0]["id"] if f else self.svc.files().create(
            body={"name": "JobPilot", "mimeType": "application/vnd.google-apps.folder"},
            fields="id").execute()["id"]

    def push(self, name, path):
        from googleapiclient.http import MediaFileUpload
        m = MediaFileUpload(str(path), resumable=False)
        q = f"name='{name}' and '{self.folder}' in parents and trashed=false"
        f = self.svc.files().list(q=q, fields="files(id)").execute()["files"]
        if f:
            self.svc.files().update(fileId=f[0]["id"], media_body=m).execute()
        else:
            self.svc.files().create(body={"name": name, "parents": [self.folder]}, media_body=m).execute()

    def pull_all(self):
        tok = None
        while True:
            r = self.svc.files().list(q=f"'{self.folder}' in parents and trashed=false",
                                      fields="nextPageToken, files(id,name)", pageToken=tok).execute()
            for f in r["files"]:
                if ".." in f["name"]:
                    continue
                dest = DATA / f["name"].replace("__", "/")
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(self.svc.files().get_media(fileId=f["id"]).execute())
            tok = r.get("nextPageToken")
            if not tok:
                break


_drive = None
def drive():
    global _drive
    if os.getenv("STORAGE", "local") != "gdrive":
        return None
    if _drive is None:
        _drive = Drive()
    return _drive


_DS = {"ok": None, "last_ok": "", "error": ""}   # Drive health, shown on the Dashboard and Settings

def _record(ok, err=""):
    if ok: _DS.update(ok=True, last_ok=datetime.utcnow().isoformat(timespec="seconds"), error="")
    else: _DS.update(ok=False, error=err[:240])

def _explain(e):
    m = str(e)
    if "invalid_grant" in m or "Token has been expired" in m:
        return ("Google rejected the saved login (invalid_grant): the token expired or was revoked. Publish your OAuth app, run "
                "scripts/get_google_token.py again, and update GOOGLE_REFRESH_TOKEN in Render.")
    if "accessNotConfigured" in m or "has not been used" in m: return "The Google Drive API is not enabled in your Google Cloud project."
    return f"{type(e).__name__}: {m[:160]}"

def drive_env_missing(): return [k for k in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REFRESH_TOKEN") if not os.getenv(k)]

def drive_status():
    if os.getenv("STORAGE", "local") != "gdrive": return {"mode": "local", "ok": None, "error": "", "last_ok": ""}
    miss = drive_env_missing()
    if miss: return {"mode": "gdrive", "ok": False, "error": "Missing settings in Render: " + ", ".join(miss), "last_ok": ""}
    return {"mode": "gdrive", **_DS}

def sync(path):
    """Mirror a file to Drive in the background (no-op for local storage)."""
    if os.getenv("STORAGE", "local") != "gdrive": return
    def _go():
        try:
            drive().push(str(Path(path).relative_to(DATA)).replace(os.sep, "__"), path); _record(True)
        except Exception as e:
            log.warning("Drive sync failed: %s", type(e).__name__); _record(False, _explain(e))
    threading.Thread(target=_go, daemon=True).start()

def restore():
    if os.getenv("STORAGE", "local") != "gdrive": return
    try:
        d = drive(); d.pull_all(); _record(True); log.info("Restored data from Google Drive")
    except Exception as e:
        log.warning("Drive restore failed: %s", type(e).__name__); _record(False, _explain(e))

def drive_test():
    """Connect, write and read back a small file. Returns (ok, message)."""
    if drive_env_missing() and os.getenv("STORAGE", "local") == "gdrive": return False, "Missing settings in Render: " + ", ".join(drive_env_missing())
    if os.getenv("STORAGE", "local") != "gdrive": return False, "Storage is set to local. Set STORAGE=gdrive in Render and redeploy."
    try:
        d = drive(); t = DATA / "healthcheck.txt"; t.write_text(datetime.utcnow().isoformat()); d.push("healthcheck.txt", t); _record(True)
        n = len(d.svc.files().list(q=f"'{d.folder}' in parents and trashed=false", fields="files(id)", pageSize=1000).execute()["files"])
        return True, f"Google Drive works. Your JobPilot folder holds {n} files."
    except Exception as e:
        _record(False, _explain(e)); return False, _explain(e)

def push_all():
    """Upload every local data file to Drive (after fixing a broken connection). Returns (uploaded, failed, first_error)."""
    ok = bad = 0; err = ""
    try: d = drive()
    except Exception as e: _record(False, _explain(e)); return 0, 0, _explain(e)
    for f in DATA.rglob("*"):
        rel = f.relative_to(DATA)
        if not f.is_file() or "browser_profile" in rel.parts or f.suffix == ".tmp" or f.name.startswith("cookies.tmp"): continue
        try: d.push(str(rel).replace(os.sep, "__"), f); ok += 1
        except Exception as e: bad += 1; err = err or _explain(e)
    _record(bad == 0, err); return ok, bad, err

# ---------- CSV helpers ----------
def read_csv(path, fields):
    p = Path(path)
    if not p.exists():
        return []
    with LOCK, p.open(newline="", encoding="utf-8") as f:
        return [dict(r) for r in csv.DictReader(f)]


def write_csv(path, fields, rows):
    p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    with LOCK:
        tmp = p.with_suffix(".tmp")
        with tmp.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore"); w.writeheader()
            for r in rows:
                w.writerow({k: r.get(k, "") for k in fields})
        os.replace(tmp, p)
    sync(p)


# ---------- users ----------
USERS = DATA / "users.csv"
def users(): return read_csv(USERS, USER_FIELDS)

def user_by(**kw):
    for u in users():
        if all(u.get(k) == v for k, v in kw.items()):
            return u

def add_user(email, password, role="user"):
    with LOCK:
        rows = users()
        u = {"id": uuid.uuid4().hex[:12], "email": email.lower().strip(), "role": role,
             "pw_hash": generate_password_hash(password), "api_token": secrets.token_urlsafe(32),
             "created": datetime.utcnow().isoformat(timespec="seconds")}
        rows.append(u); write_csv(USERS, USER_FIELDS, rows)
        return u

def verify(email, password):
    u = user_by(email=email.lower().strip())
    return u if u and check_password_hash(u["pw_hash"], password) else None

def set_password(uid, new_password):
    with LOCK:
        rows = users()
        for r in rows:
            if r["id"] == uid: r["pw_hash"] = generate_password_hash(new_password)
        write_csv(USERS, USER_FIELDS, rows)

def rotate_token(uid):
    with LOCK:
        rows = users(); tok = ""
        for r in rows:
            if r["id"] == uid:
                r["api_token"] = tok = secrets.token_urlsafe(32)
        write_csv(USERS, USER_FIELDS, rows)
        return tok


# ---------- per-user files ----------
def udir(uid):
    assert uid.isalnum()
    d = DATA / "user_data" / uid; (d / "resumes").mkdir(parents=True, exist_ok=True)
    return d

RETIRED_MODELS = {"gemini-2.5-flash-lite": "gemini-3.5-flash-lite"}   # known renames; others are handled when the provider reports them

def load_prefs(uid):
    p = udir(uid) / "prefs.json"
    saved = json.loads(p.read_text()) if p.exists() else {}
    out = json.loads(json.dumps(DEFAULT_PREFS))
    if saved.get("llm", {}).get("model") in RETIRED_MODELS: saved["llm"]["model"] = RETIRED_MODELS[saved["llm"]["model"]]
    for k, v in saved.items():
        if isinstance(out.get(k), dict) and isinstance(v, dict):
            out[k].update(v)
        else:
            out[k] = v
    return out

def save_prefs(uid, prefs):
    p = udir(uid) / "prefs.json"; p.write_text(json.dumps(prefs, indent=2)); sync(p)

def get_secret(uid, key):
    p = udir(uid) / "secrets.json"
    if not p.exists():
        return ""
    v = json.loads(p.read_text()).get(key, "")
    return _fernet().decrypt(v.encode()).decode() if v else ""

def has_secret(uid, key): return bool(get_secret(uid, key))

def set_secret(uid, key, value):
    p = udir(uid) / "secrets.json"
    d = json.loads(p.read_text()) if p.exists() else {}
    d[key] = _fernet().encrypt(value.encode()).decode(); p.write_text(json.dumps(d)); sync(p)


# ---------- applications (CSV "DB") ----------
def apps_path(uid): return udir(uid) / "applications.csv"
def list_apps(uid):
    rows = read_csv(apps_path(uid), APP_FIELDS)
    for r in rows:
        if r.get("status") == "Ready": r["status"] = "To apply"   # old name
    return rows
def known_urls(uid): return {a["url"] for a in list_apps(uid)}

def add_app(uid, **row):
    with LOCK:
        rows = list_apps(uid)
        row.setdefault("id", uuid.uuid4().hex[:10])
        row.setdefault("date", datetime.utcnow().strftime("%Y-%m-%d"))
        rows.append(row); write_csv(apps_path(uid), APP_FIELDS, rows)
        return row["id"]

def update_app(uid, app_id, **fields):
    if fields.get("status") == "Applied": fields.setdefault("applied_on", datetime.utcnow().strftime("%Y-%m-%d"))
    with LOCK:
        rows = list_apps(uid); hit = False
        for r in rows:
            if r["id"] == app_id:
                r.update(fields); hit = True
        if hit:
            write_csv(apps_path(uid), APP_FIELDS, rows)
        return hit

def get_app(uid, app_id): return next((a for a in list_apps(uid) if a["id"] == app_id), None)


# ---------- resume ----------
def base_resume(uid):
    for ext in ("pdf", "docx", "txt"):
        p = udir(uid) / f"base.{ext}"
        if p.exists():
            return p

def save_resume(uid, fs):
    ext = (fs.filename or "").rsplit(".", 1)[-1].lower()
    if ext not in ("pdf", "docx", "txt"):
        raise ValueError("Upload a PDF, DOCX or TXT file.")
    for e in ("pdf", "docx", "txt"):
        (udir(uid) / f"base.{e}").unlink(missing_ok=True)
    p = udir(uid) / f"base.{ext}"; fs.save(p); sync(p)
    return p


def applied_today(uid):
    t = datetime.utcnow().strftime("%Y-%m-%d")
    return sum(1 for a in list_apps(uid) if a.get("applied_on") == t and a["status"] == "Applied")

def save_job_text(uid, app_id, text):
    d = udir(uid) / "jobtext"; d.mkdir(exist_ok=True); (d / f"{app_id}.txt").write_text(text or ""); sync(d / f"{app_id}.txt")

def job_text(uid, app_id):
    p = udir(uid) / "jobtext" / f"{app_id}.txt"
    return p.read_text() if p.exists() else ""


def get_template(uid):
    p = udir(uid) / "template.tex"
    return p.read_text(errors="ignore") if p.exists() else ""

def save_template(uid, text):
    p = udir(uid) / "template.tex"; p.write_text(text, encoding="utf-8"); sync(p)

def delete_template(uid):
    (udir(uid) / "template.tex").unlink(missing_ok=True); (udir(uid) / "template_preview.pdf").unlink(missing_ok=True)


def seed_from_env():
    """Create the owner account (and fill missing keys) from environment variables, so a wiped server needs no manual sign-up.
    ADMIN_EMAIL + ADMIN_PASSWORD (10+ chars). Optional: LLM_PROVIDER, LLM_MODEL, LLM_BASE_URL, LLM_API_KEY, TELEGRAM_BOT_TOKEN,
    TELEGRAM_CHAT_ID, ADZUNA_APP_ID, ADZUNA_APP_KEY. Existing values are never overwritten."""
    email, pw = os.getenv("ADMIN_EMAIL", "").strip().lower(), os.getenv("ADMIN_PASSWORD", "")
    if not email or len(pw) < 10: return None
    u = user_by(email=email) or add_user(email, pw, "admin"); uid = u["id"]
    for env, key in (("LLM_API_KEY", "llm_key"), ("TELEGRAM_BOT_TOKEN", "telegram_token"), ("ADZUNA_APP_ID", "adzuna_id"), ("ADZUNA_APP_KEY", "adzuna_key")):
        if os.getenv(env) and not get_secret(uid, key): set_secret(uid, key, "".join(os.environ[env].split()))
    if not (udir(uid) / "prefs.json").exists():   # fresh/wiped account only: don't undo choices made in the app
        p = load_prefs(uid)
        for env, k in (("LLM_PROVIDER", "provider"), ("LLM_MODEL", "model"), ("LLM_BASE_URL", "base_url")):
            if os.getenv(env): p["llm"][k] = os.environ[env].strip()
        if os.getenv("TELEGRAM_CHAT_ID"): p["notify"]["telegram_chat"] = os.environ["TELEGRAM_CHAT_ID"].strip()
        save_prefs(uid, p)
    return uid
