import datetime as dt
import json

import pytest
from google.auth.exceptions import RefreshError
from google.oauth2.credentials import Credentials

from factory import gauth


def stored(expired: bool) -> str:
    exp = dt.datetime.utcnow() + (dt.timedelta(hours=-1) if expired else dt.timedelta(hours=1))
    return json.dumps({"token": "old", "refresh_token": "r", "client_id": "c", "client_secret": "s",
                       "token_uri": "https://oauth2.googleapis.com/token", "scopes": list(gauth.SCOPES),
                       "expiry": exp.isoformat() + "Z"})


def test_scopes_only_drive_file():
    assert gauth.SCOPES == ("https://www.googleapis.com/auth/drive.file",)


def test_credentials_raises_login_required_when_empty(fake_keyring):
    with pytest.raises(gauth.LoginRequired):
        gauth.credentials()


def test_credentials_refreshes_and_restores_token(fake_keyring, monkeypatch):
    fake_keyring[(gauth.SERVICE, gauth.KEY)] = stored(expired=True)

    def fake_refresh(self, request):
        self.token = "new"
        self.expiry = dt.datetime.utcnow() + dt.timedelta(hours=1)
    monkeypatch.setattr(Credentials, "refresh", fake_refresh)
    creds = gauth.credentials()
    assert creds.token == "new" and creds.valid
    assert json.loads(fake_keyring[(gauth.SERVICE, gauth.KEY)])["token"] == "new"


def test_revoked_refresh_raises_login_required(fake_keyring, monkeypatch):
    fake_keyring[(gauth.SERVICE, gauth.KEY)] = stored(expired=True)

    def boom(self, request):
        raise RefreshError("invalid_grant")
    monkeypatch.setattr(Credentials, "refresh", boom)
    with pytest.raises(gauth.LoginRequired, match="login"):
        gauth.credentials()


def test_login_stores_token_in_keychain_not_disk(fake_keyring, monkeypatch, tmp_path):
    class FakeFlow:
        def run_local_server(self, port=0):
            return Credentials(token="t", refresh_token="r", client_id="c", client_secret="s",
                               token_uri="https://oauth2.googleapis.com/token", scopes=list(gauth.SCOPES))
    secret = tmp_path / "client.json"
    secret.write_text("{}")
    monkeypatch.setattr(gauth.InstalledAppFlow, "from_client_secrets_file", lambda p, scopes: FakeFlow())
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET_FILE", str(secret))
    gauth.login()
    assert json.loads(fake_keyring[(gauth.SERVICE, gauth.KEY)])["refresh_token"] == "r"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["client.json"]


def test_cli_login_calls_gauth_login(monkeypatch):
    from factory.__main__ import main
    called = []
    monkeypatch.setattr(gauth, "login", lambda: called.append(1))
    assert main(["login"]) == 0 and called == [1]
