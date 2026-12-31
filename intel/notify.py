"""Alerts: Gmail SMTP (App Password in Keychain) -> gog -> macOS notification."""
import json
import smtplib
import subprocess
from email.message import EmailMessage

import keyring

from intel import config


def _smtp(subject: str, body: str, to: str) -> bool:
    pw = keyring.get_password("etsy-automation", "gmail_app_password")
    if not pw:
        return False
    msg = EmailMessage()
    msg["From"] = msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as s:
        s.login(to, pw.replace(" ", ""))
        s.send_message(msg)
    return True


def alert(subject: str, body: str, to: str | None = None) -> None:
    to = config.load().alert_email if to is None else to
    if to:
        for send in (_smtp, _gog):
            try:
                if send(subject, body, to):
                    return
            except Exception:
                continue
    script = f"display notification {json.dumps(body[:200], ensure_ascii=False)} with title {json.dumps(subject, ensure_ascii=False)}"
    subprocess.run(["osascript", "-e", script], check=False, timeout=30)


def _gog(subject: str, body: str, to: str) -> bool:
    subprocess.run(["gog", "gmail", "send", "--to", to, "--subject", subject, "--body", body, "--no-input"],
                   check=True, capture_output=True, timeout=60)
    return True
