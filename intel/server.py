"""Local read-only engine for the Chrome extension. 127.0.0.1 only; every request needs X-Intel-Token."""
import datetime as dt
import hmac
import json
import re
import secrets
import statistics
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import keyring

from etsy.client import Etsy
from intel import estimate as E
from intel import market, report
from intel.snapshot import batch_extras, primary_image, sale_of
from intel.spike import resolve_shop

TOKEN_KEY = ("etsy-automation", "intel_server_token")
MAX_IDS = 100
MAX_NEW_PER_REQUEST = 12  # uncached listings estimated per request; the rest come on the next page scroll


def token() -> str:
    t = keyring.get_password(*TOKEN_KEY)
    if not t:
        t = secrets.token_urlsafe(32)
        keyring.set_password(*TOKEN_KEY, t)
    return t


class Engine:
    """Answers per listing/shop. Tracked shops come from the DB; others get a cheap quick estimate, cached per day."""

    def __init__(self, conn, api: Etsy, today: str):
        self.conn, self.api, self.today = conn, api, today
        self.pending: list[int] = []  # ids left unestimated by the per-request cap (client asks again)
        r = self.conn.execute("SELECT rates_json FROM fx ORDER BY snap_date DESC LIMIT 1").fetchone()
        self.rates = json.loads(r[0]) if r else {"USD": 1.0}

    # --- cache -------------------------------------------------------------
    def _cached(self, key):
        r = self.conn.execute("SELECT json FROM quick_cache WHERE key=? AND day=?", (key, self.today)).fetchone()
        return json.loads(r[0]) if r else None

    def _store(self, key, val):
        self.conn.execute("INSERT OR REPLACE INTO quick_cache VALUES (?,?,?)", (key, self.today, json.dumps(val)))
        self.conn.commit()
        return val

    # --- listings ----------------------------------------------------------
    def listing(self, lid: int) -> dict | None:
        got = self.listings([lid])
        return got[0] if got else None

    def listings(self, ids: list[int]) -> list[dict]:
        """Cached first; at most MAX_NEW_PER_REQUEST new estimates (each costs Etsy calls). Missing ids are
        negative-cached for the day so dead/hidden listings are not refetched on every page view."""
        out = {i: self._cached(f"listing:{i}") for i in ids}
        uncached = [i for i in ids if out[i] is None]
        missing, self.pending = uncached[:MAX_NEW_PER_REQUEST], uncached[MAX_NEW_PER_REQUEST:]
        if missing:
            self._monthly = {}
            found = self.api.get("/listings/batch", listing_ids=",".join(map(str, missing)),
                                 includes="Images,BuyerPrice,Videos", buyer_country="US").get("results", [])
            for l in found:
                out[l["listing_id"]] = self._store(f"listing:{l['listing_id']}", self._estimate(l))
            for i in set(missing) - {l["listing_id"] for l in found}:
                out[i] = self._store(f"listing:{i}", {"missing": True})
        return [out[i] for i in ids if out.get(i) and not out[i].get("missing")]

    def _usd(self, amount, cur):
        return amount if cur == "USD" else (amount / self.rates[cur] if self.rates.get(cur) else None)

    def _estimate(self, l: dict) -> dict:
        p = l["price"]
        price, cur = p["amount"] / p["divisor"], p["currency_code"]
        sale, pct = sale_of(l)
        age = max((dt.date.fromisoformat(self.today) - dt.date.fromtimestamp(l.get("original_creation_timestamp") or 0)).days, 0)
        stats = market.shop_stats(self.conn, self.api, [l["shop_id"]], self.today)[l["shop_id"]]
        ratio = (stats["sold"] or 0) / max(stats["reviews"] or 0, 1)
        tracked = self._shop_monthly(l["shop_id"]).get(l["listing_id"]) if self._tracked(l["shop_id"]) else None
        usd = self._usd(sale if sale is not None else price, cur)
        if tracked:
            sales_m, rev_usd, basis, reviews, lifetime = tracked.sales_est, tracked.revenue_est_usd, tracked.basis, None, None
        else:
            reviews = self.api.get(f"/listings/{l['listing_id']}/reviews", limit=1).get("count", 0)  # 1 call, count only
            lifetime = reviews * ratio
            sales_m = lifetime / max(age / 30.4, 1)
            rev_usd, basis = (None if usd is None else sales_m * usd), "quick"
        # Recent pace: reviews left in the last 30 days x the shop's sales-per-review (1 call).
        recent = self._recent_count(f"/listings/{l['listing_id']}/reviews") * ratio
        return {"listing_id": l["listing_id"], "title": l.get("title"), "shop_id": l["shop_id"], "age_days": age,
                "price": price, "currency": cur, "sale_price": sale, "discount_pct": pct,
                "views": l.get("views"), "favs": l.get("num_favorers"), "tags": l.get("tags") or [],
                "reviews": reviews, "sales_per_review": None if ratio is None else round(ratio, 1),
                "est_lifetime_sales": None if lifetime is None else round(lifetime),
                "est_sales_month": round(sales_m, 1),
                "est_revenue_usd_month": None if rev_usd is None else round(rev_usd, 2),
                "est_revenue_nzd_month": None if rev_usd is None or not self.rates.get("NZD") else round(rev_usd * self.rates["NZD"], 2),
                "basis": basis, "image": primary_image(l),
                "est_sales_month_recent": round(recent, 1),
                "est_revenue_usd_month_recent": None if usd is None else round(recent * usd, 2),
                "images": len(l.get("images") or []), "has_video": bool(l.get("videos")),
                "shop_name": stats["shop_name"], "shop_lifetime_sales": stats["sold"]}

    def _recent_count(self, path: str, days: int = 30) -> int:
        now = int(time.time())
        return self.api.get(path, limit=1, min_created=now - days * 86400, max_created=now).get("count", 0)

    def _shop_monthly(self, shop_id) -> dict:
        """listing_monthly_est is whole-shop work: compute once per shop per request."""
        cache = getattr(self, "_monthly", None)
        if cache is None:
            cache = self._monthly = {}
        if shop_id not in cache:
            cache[shop_id] = E.listing_monthly_est(self.conn, shop_id)
        return cache[shop_id]

    def _tracked(self, shop_id) -> bool:
        return bool(E.ok_snapshots(self.conn, shop_id))

    # --- shops -------------------------------------------------------------
    def shop(self, name: str) -> dict:
        hit = self._cached(f"shop:{name.lower()}")
        if hit:
            return hit
        row = self.conn.execute("SELECT shop_id FROM shops WHERE lower(shop_name)=lower(?)", (name,)).fetchone()
        if row and self._tracked(row[0]):
            val = {"tracked": True, **report.shop_report(self.conn, name), "top": report.top(self.conn, name, "revenue", 10)}
        else:
            sid = resolve_shop(self.api, name)["shop_id"]
            shop = self.api.get(f"/shops/{sid}")
            ratio = (shop.get("transaction_sold_count") or 0) / max(shop.get("review_count") or 0, 1)
            sales_m = self._recent_count(f"/shops/{sid}/reviews") * ratio
            ids = [x["listing_id"] for x in self.api.get(f"/shops/{sid}/listings/active", limit=100).get("results", [])]
            prices = []
            if ids:
                for l in self.api.get("/listings/batch", listing_ids=",".join(map(str, ids)), includes="BuyerPrice",
                                      buyer_country="US").get("results", []):
                    sale, _ = sale_of(l)
                    p = l["price"]
                    usd = self._usd(sale if sale is not None else p["amount"] / p["divisor"], p["currency_code"])
                    if usd is not None:
                        prices.append(usd)
            med = round(statistics.median(prices), 2) if prices else None
            age_m = max((time.time() - (shop.get("create_date") or time.time())) / 86400 / 30.4, 1)
            val = {"tracked": False, "shop": shop.get("shop_name"), "lifetime_sales": shop.get("transaction_sold_count"),
                   "reviews": shop.get("review_count"), "rating": shop.get("review_average"),
                   "sales_per_review": round(ratio, 1), "listing_count": shop.get("listing_active_count"),
                   "shop_age_months": round(age_m), "est_sales_month": round(sales_m),
                   "median_realised_price_usd": med,
                   "est_revenue_usd_month": None if med is None else round(sales_m * med),
                   "lifetime_avg_sales_month": round((shop.get("transaction_sold_count") or 0) / age_m, 1),
                   "note": "Est sales/mo = reviews in the last 30 days x sales-per-review. Revenue uses the median sale price."}
        return self._store(f"shop:{name.lower()}", val)


def make_server(engine_factory, tok: str, port: int = 8765) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: dict):
            data = json.dumps(body, default=str).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if not hmac.compare_digest(self.headers.get("X-Intel-Token", ""), tok):
                return self._send(401, {"error": "unauthorized"})
            path, _, query = self.path.partition("?")
            try:
                if m := re.fullmatch(r"/listing/(\d{1,15})", path):
                    got = engine_factory().listing(int(m[1]))
                    return self._send(200, got) if got else self._send(404, {"error": "listing not found or inactive"})
                if path == "/listings":
                    raw = dict(p.split("=", 1) for p in query.split("&") if "=" in p).get("ids", "")
                    ids = raw.split(",") if raw else []
                    if not ids or len(ids) > MAX_IDS or not all(re.fullmatch(r"\d{1,15}", i) for i in ids):
                        return self._send(400, {"error": f"ids must be 1-{MAX_IDS} numeric listing ids"})
                    eng = engine_factory()
                    res = eng.listings([int(i) for i in ids])
                    return self._send(200, {"results": res, "pending": list(getattr(eng, "pending", []))})
                if m := re.fullmatch(r"/shop/([A-Za-z0-9]{1,40})", path):
                    return self._send(200, engine_factory().shop(m[1]))
                return self._send(404, {"error": "not found"})
            except Exception as e:  # never leak a traceback to the browser
                return self._send(502, {"error": type(e).__name__})

        def log_message(self, *a):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve(cfg, port: int = 8765) -> None:
    from intel.db import connect

    def factory():
        return Engine(connect(cfg.db_path), Etsy(cfg.keystring, user_auth=True, api_key_format=cfg.api_key_format),
                      dt.date.today().isoformat())

    srv = make_server(factory, token(), port)
    print(f"intel engine on http://127.0.0.1:{port} (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.server_close()
