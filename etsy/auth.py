"""Etsy OAuth2 PKCE login + rotating refresh token stored in macOS Keychain."""
import base64
import hashlib
import secrets
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

import keyring
import requests

SERVICE = "etsy-automation"
AUTH_URL = "https://www.etsy.com/oauth/connect"
TOKEN_URL = "https://api.etsy.com/v3/public/oauth/token"
REDIRECT = "http://localhost:3003/oauth/redirect"
SCOPES = "listings_r listings_w listings_d shops_r shops_w transactions_r"

_cache: dict[str, tuple[str, float]] = {}


class AuthExpired(Exception):
    """Refresh token missing/expired: run `python -m intel auth`."""


def pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def _store(tokens: dict) -> str:
    # Rotation: persist the new refresh token before anything uses the access token.
    keyring.set_password(SERVICE, "etsy_refresh_token", tokens["refresh_token"])
    return tokens["access_token"]


def access_token(keystring: str) -> str:
    hit = _cache.get(keystring)
    if hit and hit[1] - 300 > time.time():
        return hit[0]
    refresh = keyring.get_password(SERVICE, "etsy_refresh_token")
    if not refresh:
        raise AuthExpired("No Etsy refresh token stored")
    r = requests.post(TOKEN_URL, data={"grant_type": "refresh_token", "client_id": keystring,
                                       "refresh_token": refresh}, timeout=30)
    if r.status_code in (400, 401):
        raise AuthExpired(f"Etsy refresh rejected: {r.text[:200]}")
    r.raise_for_status()
    tokens = r.json()
    token = _store(tokens)
    _cache[keystring] = (token, time.time() + tokens.get("expires_in", 3600))
    return token


def login(keystring: str) -> None:
    verifier, challenge = pkce_pair()
    state = secrets.token_urlsafe(24)
    got: dict = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if q.get("state", [""])[0] == state and "code" in q:
                got["code"] = q["code"][0]
                msg = b"Etsy connected. You can close this tab."
            else:
                msg = b"State mismatch or missing code. Run auth again."
            self.send_response(200)
            self.end_headers()
            self.wfile.write(msg)

        def log_message(self, *a):
            pass

    params = {"response_type": "code", "client_id": keystring, "redirect_uri": REDIRECT,
              "scope": SCOPES, "state": state, "code_challenge": challenge,
              "code_challenge_method": "S256"}
    server = HTTPServer(("127.0.0.1", 3003), Handler)
    webbrowser.open(AUTH_URL + "?" + urllib.parse.urlencode(params))
    server.timeout = 300
    server.handle_request()
    server.server_close()
    if "code" not in got:
        raise AuthExpired("Login failed: no code received (state mismatch or timeout)")
    r = requests.post(TOKEN_URL, data={"grant_type": "authorization_code", "client_id": keystring,
                                       "redirect_uri": REDIRECT, "code": got["code"],
                                       "code_verifier": verifier}, timeout=30)
    r.raise_for_status()
    _store(r.json())
