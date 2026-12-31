"""Thin Etsy v3 client: api-key header, optional OAuth, throttle, backoff, pagination."""
import time
from typing import Iterator

import keyring
import requests

from etsy import auth

BASE = "https://openapi.etsy.com/v3/application"
BACKOFF = [1, 2, 4, 8, 16]


class EtsyError(Exception):
    pass


class Etsy:
    def __init__(self, keystring: str, user_auth: bool = False, api_key_format: str = "pair",
                 min_interval: float = 0.25):
        self.keystring = keystring
        self.user_auth = user_auth
        self.min_interval = min_interval  # 4 req/s
        self.sleep = time.sleep  # backoff sleep (patched in tests)
        self._last = 0.0
        if api_key_format == "pair":
            secret = keyring.get_password(auth.SERVICE, "etsy_shared_secret")
            if not secret:
                raise EtsyError("No Etsy shared secret in Keychain: run `keyring set etsy-automation etsy_shared_secret`")
            self.api_key = f"{keystring}:{secret}"
        else:
            self.api_key = keystring

    def _headers(self) -> dict:
        h = {"x-api-key": self.api_key}
        if self.user_auth:
            h["Authorization"] = "Bearer " + auth.access_token(self.keystring)
        return h

    def request(self, method: str, path: str, **kw) -> dict:
        for attempt in range(len(BACKOFF) + 1):
            wait = self._last + self.min_interval - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            try:
                r = requests.request(method, BASE + path, headers=self._headers(), timeout=60, **kw)
                status = r.status_code
            except (requests.ConnectionError, requests.Timeout) as e:
                r, status = None, repr(e)
            if r is None or status == 429 or status >= 500:
                last_said = r.text[:200] if r is not None else status
                if attempt == len(BACKOFF):
                    break
                self.sleep(BACKOFF[attempt])
                continue
            if status >= 400:
                raise EtsyError(f"{method} {path} -> {status}: {r.text[:300]}")
            return r.json() if r.content else {}
        raise EtsyError(f"{method} {path} -> {status} after {len(BACKOFF)} retries: {last_said}")

    def get(self, path: str, **params) -> dict:
        return self.request("GET", path, params=params)

    def post(self, path: str, **kw) -> dict:
        return self.request("POST", path, **kw)

    def put(self, path: str, **kw) -> dict:
        return self.request("PUT", path, **kw)

    def patch(self, path: str, **kw) -> dict:
        return self.request("PATCH", path, **kw)

    def delete(self, path: str, **kw) -> dict:
        return self.request("DELETE", path, **kw)

    def paginate(self, path: str, **params) -> Iterator[dict]:
        offset = 0
        while True:
            page = self.get(path, limit=100, offset=offset, **params)
            results = page.get("results", [])
            yield from results
            offset += len(results)
            if len(results) < 100 or offset >= page.get("count", 0):
                return
