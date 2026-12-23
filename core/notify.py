import logging, os, re, smtplib
from email.message import EmailMessage
import requests
from . import store

log = logging.getLogger("jobpilot")
TG_HELP = {"unauthorized": "Bot token is invalid. Copy it again from @BotFather (format 123456:ABC...).",
           "chat not found": "Chat ID is wrong, or you never pressed Start in your bot. Open the bot in Telegram, press Start, then use 'Find my Telegram chat ID'.",
           "can't initiate": "Open your bot in Telegram and press Start first, so it is allowed to message you.",
           "blocked": "You blocked the bot in Telegram. Unblock it and press Start."}

def _tg_msg(desc): 
    d = (desc or "").lower()
    return next((v for k, v in TG_HELP.items() if k in d), desc or "unknown error")

def send(uid, subject, body):
    """Send via Telegram and/or SMTP. Returns {channel: (ok, message)}. Empty dict = nothing configured."""
    n = store.load_prefs(uid)["notify"]; res = {}
    tok, chat = store.get_secret(uid, "telegram_token"), n.get("telegram_chat", "")
    if tok or chat:
        if not (tok and chat): res["telegram"] = (False, "Telegram needs BOTH a bot token and a chat ID.")
        else:
            try:
                j = requests.post(f"https://api.telegram.org/bot{tok}/sendMessage", timeout=15,
                                  json={"chat_id": chat, "text": f"{subject}\n\n{body}"[:4000], "disable_web_page_preview": True}).json()
                res["telegram"] = (True, "sent") if j.get("ok") else (False, _tg_msg(j.get("description")))
            except Exception as e: res["telegram"] = (False, f"Could not reach Telegram ({type(e).__name__}).")
    pw = store.get_secret(uid, "smtp_pass")
    if n.get("smtp_host") or n.get("email_to") or pw:
        if not (n.get("smtp_host") and n.get("email_to") and pw): res["email"] = (False, "Email needs recipient, SMTP host and password.")
        else:
            try:
                m = EmailMessage(); m["Subject"] = subject; m["From"] = n.get("smtp_user") or n["email_to"]; m["To"] = n["email_to"]; m.set_content(body)
                with smtplib.SMTP(n["smtp_host"], int(n.get("smtp_port") or 587), timeout=20) as s:
                    s.starttls(); s.login(n.get("smtp_user") or n["email_to"], pw); s.send_message(m)
                res["email"] = (True, "sent")
            except Exception as e: res["email"] = (False, f"{type(e).__name__}: check host, port, user and App Password.")
    for ch, (ok, msg) in res.items():
        if not ok: log.warning("notify %s failed: %s", ch, msg)
    return res

def summarize(res):
    if not res: return False, "No notification channel is set up yet (Settings -> Notifications)."
    ok = all(v[0] for v in res.values())
    return ok, "; ".join(f"{k}: {'sent' if v[0] else v[1]}" for k, v in res.items())

def telegram_detect(uid):
    """Find the chat ID of whoever last messaged the bot. Returns (ok, chat_id_or_message)."""
    tok = store.get_secret(uid, "telegram_token")
    if not tok: return False, "Save your bot token first."
    try:
        me = requests.get(f"https://api.telegram.org/bot{tok}/getMe", timeout=15).json()
        if not me.get("ok"): return False, _tg_msg(me.get("description"))
        j = requests.get(f"https://api.telegram.org/bot{tok}/getUpdates", timeout=15).json()
    except Exception as e: return False, f"Could not reach Telegram ({type(e).__name__})."
    if not j.get("ok"): return False, _tg_msg(j.get("description")) + " (If you set a webhook for this bot, remove it.)"
    for u in reversed(j.get("result", [])):
        m = u.get("message") or u.get("edited_message") or u.get("channel_post")
        if m: return True, str(m["chat"]["id"])
    return False, f"Bot @{me['result'].get('username')} is valid, but has no messages yet. Open it in Telegram, press Start (or send 'hi'), then try again."

def valid_chat(c): return bool(re.fullmatch(r"-?\d{5,20}|@[A-Za-z0-9_]{5,}", c or ""))


def mail_configured(): return bool(os.getenv("SMTP_HOST") and os.getenv("SMTP_PASS"))

def send_mail(to, subject, body):
    """Server-wide mail (env SMTP_*), used for password resets. Returns (ok, message)."""
    if not mail_configured(): return False, "Server email is not configured."
    try:
        m = EmailMessage(); m["Subject"] = subject; m["To"] = to
        m["From"] = os.getenv("SMTP_FROM") or os.getenv("SMTP_USER") or to; m.set_content(body)
        with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT", "587")), timeout=20) as s:
            s.starttls(); s.login(os.getenv("SMTP_USER") or m["From"], os.environ["SMTP_PASS"]); s.send_message(m)
        return True, "sent"
    except Exception as e:
        log.warning("send_mail failed: %s", type(e).__name__); return False, type(e).__name__
