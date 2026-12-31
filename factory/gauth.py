"""Google login for the factory. drive.file only; the token lives in the macOS Keychain, never on disk."""
import json
import os
from pathlib import Path

import keyring
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = ("https://www.googleapis.com/auth/drive.file",)
SERVICE, KEY = "untitledledger-google", "token"
RELOGIN = "Google login expired or missing: run `python -m factory login`"


class LoginRequired(Exception):
    pass


def _save(creds: Credentials) -> None:
    keyring.set_password(SERVICE, KEY, creds.to_json())


def credentials() -> Credentials:
    raw = keyring.get_password(SERVICE, KEY)
    if not raw:
        raise LoginRequired(RELOGIN)
    creds = Credentials.from_authorized_user_info(json.loads(raw), list(SCOPES))
    if not creds.valid:
        if not creds.refresh_token:
            raise LoginRequired(RELOGIN)
        try:
            creds.refresh(Request())
        except RefreshError as e:
            raise LoginRequired(f"{RELOGIN} ({e})") from e
        _save(creds)
    return creds


def login() -> None:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    secret = os.environ["GOOGLE_CLIENT_SECRET_FILE"]
    flow = InstalledAppFlow.from_client_secrets_file(secret, list(SCOPES))
    _save(flow.run_local_server(port=0))


def services():
    creds = credentials()
    return (build("drive", "v3", credentials=creds, cache_discovery=False),
            build("sheets", "v4", credentials=creds, cache_discovery=False))
