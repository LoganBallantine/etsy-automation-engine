import subprocess

import pytest

from intel import notify

pytestmark = pytest.mark.usefixtures("fake_keyring")  # never touch the real Keychain / send real mail


def test_alert_uses_gog_then_falls_back_to_osascript(monkeypatch):
    calls = []

    def fake_run(cmd, **kw):
        calls.append(cmd[0])
        if cmd[0] == "gog":
            raise subprocess.CalledProcessError(1, cmd)

    monkeypatch.setattr(subprocess, "run", fake_run)
    notify.alert("Subj", "Body", to="x@example.com")
    assert calls == ["gog", "osascript"]


def test_alert_without_recipient_skips_email(monkeypatch):
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: calls.append(cmd[0]))
    notify.alert("Subj", "Body", to="")
    assert calls == ["osascript"]


def test_alert_prefers_gmail_smtp_when_app_password_set(monkeypatch, fake_keyring):
    import smtplib
    sent = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            sent["host"] = (host, port)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def login(self, user, pw):
            sent["login"] = (user, pw)

        def send_message(self, msg):
            sent["to"], sent["subject"] = msg["To"], msg["Subject"]

    fake_keyring[("etsy-automation", "gmail_app_password")] = "abcd efgh ijkl mnop"
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTP)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no fallback")))
    notify.alert("Subj", "Body", to="me@example.com")
    assert sent == {"host": ("smtp.gmail.com", 465), "login": ("me@example.com", "abcdefghijklmnop"),
                    "to": "me@example.com", "subject": "Subj"}
