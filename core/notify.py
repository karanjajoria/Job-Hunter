import logging, smtplib
from email.message import EmailMessage
import requests
from . import store

log = logging.getLogger("jobpilot")

def send(uid, subject, body):
    """Send via Telegram and/or SMTP, whichever the user configured. Returns list of channels used."""
    n = store.load_prefs(uid)["notify"]; used = []
    tok = store.get_secret(uid, "telegram_token")
    if tok and n.get("telegram_chat"):
        try:
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage", timeout=15,
                          json={"chat_id": n["telegram_chat"], "text": f"{subject}\n\n{body}"[:4000],
                                "disable_web_page_preview": True}).raise_for_status()
            used.append("telegram")
        except Exception as e: log.warning("telegram failed: %s", e)
    pw = store.get_secret(uid, "smtp_pass")
    if n.get("smtp_host") and n.get("email_to") and pw:
        try:
            m = EmailMessage(); m["Subject"] = subject; m["From"] = n.get("smtp_user") or n["email_to"]
            m["To"] = n["email_to"]; m.set_content(body)
            with smtplib.SMTP(n["smtp_host"], int(n.get("smtp_port") or 587), timeout=20) as s:
                s.starttls(); s.login(n.get("smtp_user") or n["email_to"], pw); s.send_message(m)
            used.append("email")
        except Exception as e: log.warning("smtp failed: %s", e)
    return used
