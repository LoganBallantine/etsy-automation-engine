"""Daily snapshot of tracked shops: one transaction per run, partial runs never count."""
import json
import time
from dataclasses import dataclass, field

import requests

from etsy.client import Etsy
from intel.gaps import gap_text  # praise text is never stored
from intel.spike import resolve_shop

FX_URL = "https://api.frankfurter.app/latest"
REVIEW_OVERLAP_S = 2 * 86400
ETSY_EPOCH = 1_104_537_600  # 2005-01-01. Etsy ignores min/max_created near 0 (returns everything) -> endless bisection


def fetch_fx() -> dict:
    r = requests.get(FX_URL, params={"from": "USD"}, timeout=30)  # all currencies: keyword scans are worldwide
    r.raise_for_status()
    return {"USD": 1.0, **r.json()["rates"]}


@dataclass
class RunResult:
    run_id: int
    failed: dict[str, str] = field(default_factory=dict)  # shop name -> error


def _fx(conn, fx_fetch) -> dict:
    try:
        return fx_fetch()
    except Exception:
        last = conn.execute("SELECT rates_json FROM fx ORDER BY snap_date DESC LIMIT 1").fetchone()
        if not last:
            raise
        return json.loads(last[0])


def sale_of(listing: dict, now: float | None = None) -> tuple[float | None, int | None]:
    """Active % off from buyer_price (needs includes=BuyerPrice&buyer_country). (sale_amount, pct) or (None, None)."""
    bp = listing.get("buyer_price") or {}
    now = time.time() if now is None else now
    start, end = bp.get("discount_start_epoch"), bp.get("discount_end_epoch")  # None = open-ended
    if not bp.get("has_discount") or (start is not None and now < start) or (end is not None and now > end):
        return None, None
    d, base = bp.get("discounted_price") or {}, listing.get("price") or {}
    if not d or (base and d.get("currency_code") != base.get("currency_code")):
        return None, None  # never store a sale amount in a different currency from the list price
    return d["amount"] / d["divisor"], bp.get("discount_percentage")


def batch_extras(api: Etsy, listing_ids: list[int]) -> dict[int, dict]:
    """findAllActiveListingsByShop has no includes; getListingsByListingIds gives images + buyer (sale) price."""
    out = {}
    for i in range(0, len(listing_ids), 100):
        ids = ",".join(map(str, listing_ids[i:i + 100]))
        for l in api.get("/listings/batch", listing_ids=ids, includes="Images,BuyerPrice",
                         buyer_country="US").get("results", []):
            sale, pct = sale_of(l)
            out[l["listing_id"]] = {"image": primary_image(l), "sale_amount": sale, "discount_pct": pct}
    return out


SORTS = [(on, order) for on in ("created", "price", "updated", "score") for order in ("desc", "asc")]


def active_listings(api: Etsy, sid: int) -> tuple[list[dict], int]:
    """Etsy serves only offset 0 for other shops' listings. Over 100 listings: union of sort orders
    (live: 232/236 for a 236-listing shop). Returns (listings, total active count)."""
    first = api.get(f"/shops/{sid}/listings/active", limit=100)
    total, seen = first.get("count", 0), {l["listing_id"]: l for l in first.get("results", [])}
    for on, order in SORTS:
        if len(seen) >= total:
            break
        for l in api.get(f"/shops/{sid}/listings/active", limit=100, sort_on=on, sort_order=order).get("results", []):
            seen.setdefault(l["listing_id"], l)
    return list(seen.values()), total


def reviews_windowed(api: Etsy, sid: int, lo: int, hi: int) -> list[dict]:
    """Offset 0 only: split [lo, hi] by created time until each window holds <= 100 reviews."""
    lo = max(lo, ETSY_EPOCH)
    page = api.get(f"/shops/{sid}/reviews", limit=100, min_created=lo, max_created=hi)
    if page.get("count", 0) <= 100 or hi - lo < 1:
        return page.get("results", [])
    mid = (lo + hi) // 2
    return reviews_windowed(api, sid, lo, mid) + reviews_windowed(api, sid, mid + 1, hi)


def start_run(conn, job: str) -> int:
    cur = conn.execute("INSERT INTO runs(job, started_ts, status) VALUES (?, ?, 'running')", (job, int(time.time())))
    conn.commit()
    return cur.lastrowid


def finish_run(conn, run_id: int, status: str, error: str | None = None) -> None:
    # Append, never overwrite: coverage notes written during the run must survive.
    conn.execute("UPDATE runs SET finished_ts=?, status=?, "
                 "error=CASE WHEN ? IS NULL THEN error WHEN error IS NULL THEN ? ELSE error || '; ' || ? END "
                 "WHERE run_id=?", (int(time.time()), status, error, error, error, run_id))
    conn.commit()


def price_of(listing: dict) -> tuple[float, str]:
    p = listing["price"]
    return p["amount"] / p["divisor"], p["currency_code"]


def primary_image(listing: dict) -> str | None:
    imgs = sorted(listing.get("images") or [], key=lambda i: i.get("rank", 99))
    return imgs[0].get("url_570xN") if imgs else None


def _snap_shop(conn, api: Etsy, name: str, snap_date: str, run_id: int) -> None:
    sid = resolve_shop(api, name)["shop_id"]
    shop = api.get(f"/shops/{sid}")
    conn.execute("INSERT OR REPLACE INTO shops VALUES (?,?,?,?)",
                 (sid, shop["shop_name"], shop.get("url"), shop.get("create_date")))
    conn.execute("INSERT OR REPLACE INTO shop_snapshots VALUES (?,?,?,?,?,?,?)",
                 (sid, snap_date, shop.get("transaction_sold_count"), shop.get("review_count"),
                  shop.get("num_favorers"), shop.get("listing_active_count"), run_id))
    listings, total = active_listings(api, sid)
    if len(listings) < total:
        conn.execute("UPDATE runs SET error=coalesce(error || '; ', '') || ? WHERE run_id=?",
                     (f"{name}: {len(listings)}/{total} listings visible", run_id))
    extras = batch_extras(api, [l["listing_id"] for l in listings])
    # Incremental: only reviews since this shop's previous ok snapshot (2-day overlap; PK dedupes).
    prev = conn.execute("SELECT max(r.started_ts) FROM shop_snapshots s JOIN runs r USING(run_id) "
                        "WHERE s.shop_id=? AND r.status='ok'", (sid,)).fetchone()[0]
    lo = prev - REVIEW_OVERLAP_S if prev else 0
    for r in reviews_windowed(api, sid, lo, int(time.time())):
        conn.execute("INSERT OR REPLACE INTO reviews VALUES (?,?,?,?,?,?)",
                     (sid, r["listing_id"], r.get("rating"), gap_text(r), r.get("language"),
                      r.get("create_timestamp") or r.get("created_timestamp")))
    per_listing = dict(conn.execute("SELECT listing_id, count(*) FROM reviews WHERE shop_id=? GROUP BY listing_id",
                                    (sid,)).fetchall())
    for l in listings:
        amount, cur = price_of(l)
        conn.execute("INSERT OR REPLACE INTO listings VALUES (?,?,?,?,?,?)",
                     (l["listing_id"], sid, l["title"], l.get("original_creation_timestamp"),
                      l.get("url"), extras.get(l["listing_id"], {}).get("image")))
        x = extras.get(l["listing_id"], {})
        conn.execute("INSERT OR REPLACE INTO listing_snapshots (listing_id, snap_date, price_amount, currency, views, "
                     "num_favorers, review_count, tags, run_id, sale_amount, discount_pct) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                     (l["listing_id"], snap_date, amount, cur, l.get("views"), l.get("num_favorers"),
                      per_listing.get(l["listing_id"], 0), json.dumps(l.get("tags") or []), run_id,
                      x.get("sale_amount"), x.get("discount_pct")))


def run(conn, api: Etsy, shop_names: list[str], snap_date: str, fx_fetch=fetch_fx) -> RunResult:
    """Each shop commits atomically (savepoint); a bad shop is skipped and reported, not fatal.
    Run is 'ok' if at least one shop succeeded; shops that failed simply have no row that day (a gap)."""
    res = RunResult(start_run(conn, "snapshot"))
    try:
        conn.execute("INSERT OR REPLACE INTO fx VALUES (?,?)", (snap_date, json.dumps(_fx(conn, fx_fetch))))
        for name in shop_names:
            conn.execute("SAVEPOINT shop")
            try:
                _snap_shop(conn, api, name, snap_date, res.run_id)
                conn.execute("RELEASE shop")
            except Exception as e:
                conn.execute("ROLLBACK TO shop")
                conn.execute("RELEASE shop")
                res.failed[name] = repr(e)[:300]
        if shop_names and len(res.failed) == len(shop_names):
            raise RuntimeError(f"all shops failed: {res.failed}")
        conn.commit()
    except Exception as e:
        conn.rollback()
        finish_run(conn, res.run_id, "failed", repr(e)[:500])
        raise
    finish_run(conn, res.run_id, "ok", json.dumps(res.failed) if res.failed else None)
    return res
