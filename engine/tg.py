"""Telegram transport for @EtsyProductBot. Only the configured chat is ever obeyed."""
import os
from dataclasses import dataclass
from pathlib import Path

import requests

API = "https://api.telegram.org/bot{token}/{method}"
LIMIT = 4000


@dataclass(frozen=True)
class Decision:
    update_id: int
    kind: str  # ok | no | text
    text: str


def _env(name: str) -> str:
    if name in os.environ:
        return os.environ[name]
    from dotenv import dotenv_values
    return dotenv_values(Path(__file__).resolve().parents[1] / ".env")[name]


def send(text: str, *, token=None, chat=None, photo: Path | None = None, session=requests) -> int:
    token, chat = token or _env("TG_BOT_TOKEN"), chat or _env("TG_CHAT_ID")
    last = 0
    if photo:
        with open(photo, "rb") as f:
            r = session.post(API.format(token=token, method="sendPhoto"), data={"chat_id": chat, "caption": text[:1000]}, files={"photo": f}, timeout=60)
        r.raise_for_status()
        return r.json()["result"]["message_id"]
    for i in range(0, len(text), LIMIT) if text else [0]:
        r = session.post(API.format(token=token, method="sendMessage"), data={"chat_id": chat, "text": text[i:i + LIMIT]}, timeout=30)
        r.raise_for_status()
        last = r.json()["result"]["message_id"]
    return last


def updates(offset: int, *, token=None, session=requests) -> list[dict]:
    token = token or _env("TG_BOT_TOKEN")
    r = session.get(API.format(token=token, method="getUpdates"), params={"offset": offset, "timeout": 0}, timeout=30)
    r.raise_for_status()
    return r.json()["result"]


def parse(update: dict, *, chat=None) -> Decision | None:
    chat = str(chat or _env("TG_CHAT_ID"))
    m = update.get("message") or {}
    if str(m.get("chat", {}).get("id")) != chat:
        return None
    parts = (m.get("text") or "").strip().split(None, 1)
    if not parts:
        return None
    cmd, rest = parts[0].lower().split("@")[0], (parts[1].strip() if len(parts) > 1 else "")
    if cmd in ("/ok", "/no"):
        return Decision(update["update_id"], cmd[1:], "")
    if cmd == "/text" and rest:
        return Decision(update["update_id"], "text", rest)
    return None
