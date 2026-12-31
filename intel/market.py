"""eRank-style market research on top of keyword scans: top sellers, long-tail, listing audit, rank check."""
import json
import statistics
from collections import Counter

from etsy.client import Etsy

Engine = None  # intel.server.Engine, resolved lazily (server imports market -> avoid a circular import)


def _latest_rows(conn, keyword: str):
    d = conn.execute("SELECT max(snap_date) FROM keyword_results WHERE keyword=?", (keyword,)).fetchone()[0]
    if d is None:
        raise LookupError(f"keyword not scanned yet: {keyword} (run `intel keywords`)")
    return conn.execute("SELECT * FROM keyword_results WHERE keyword=? AND snap_date=? ORDER BY rank",
                        (keyword, d)).fetchall()


def shop_stats(conn, api: Etsy, shop_ids: list[int], snap_date: str) -> dict[int, dict]:
    """Exact shop totals, fetched at most once per shop per day."""
    out = {}
    for sid in shop_ids:
        row = conn.execute("SELECT * FROM shop_stats WHERE shop_id=? AND snap_date=?", (sid, snap_date)).fetchone()
        if row is None:
            s = api.get(f"/shops/{sid}")
            conn.execute("INSERT OR REPLACE INTO shop_stats VALUES (?,?,?,?,?,?,?)",
                         (sid, snap_date, s.get("shop_name"), s.get("transaction_sold_count"), s.get("review_count"),
                          s.get("listing_active_count"), s.get("create_date")))
            conn.commit()
            row = conn.execute("SELECT * FROM shop_stats WHERE shop_id=? AND snap_date=?", (sid, snap_date)).fetchone()
        out[sid] = dict(row)
    return out


def top_sellers(conn, api: Etsy, keyword: str, snap_date: str, n: int = 20) -> list[dict]:
    """Shops holding the keyword's top-100 results, ranked by exact lifetime sales."""
    rows = _latest_rows(conn, keyword)
    held = Counter(r["shop_id"] for r in rows)
    prices: dict[int, list[float]] = {}
    for r in rows:
        prices.setdefault(r["shop_id"], []).append(r["price_amount"])
    stats = shop_stats(conn, api, list(held), snap_date)
    out = [{"shop_name": s["shop_name"], "sold": s["sold"], "reviews": s["reviews"],
            "sales_per_review": round((s["sold"] or 0) / max(s["reviews"] or 0, 1), 1),
            "listings": s["listing_count"], "listings_in_top100": held[sid],
            "median_price": round(statistics.median(prices[sid]), 2)} for sid, s in stats.items()]
    out.sort(key=lambda x: x["sold"] or 0, reverse=True)
    return out[:n]


def longtail(conn, keyword: str, n: int = 30, min_count: int = 3) -> list[dict]:
    """Multi-word tags and tag pairs that co-occur in >= min_count top results, ranked by count x median favs."""
    rows = _latest_rows(conn, keyword)
    counts: Counter = Counter()
    favs: dict[str, list[int]] = {}
    for r in rows:
        tags = sorted({t.lower().strip() for t in json.loads(r["tags"]) if t.strip()})
        phrases = [t for t in tags if " " in t]
        phrases += [f"{a} + {b}" for i, a in enumerate(phrases) for b in phrases[i + 1:]]
        for p in phrases:
            counts[p] += 1
            favs.setdefault(p, []).append(r["num_favorers"] or 0)
    out = [{"phrase": p, "count": c, "median_favs": statistics.median(favs[p])}
           for p, c in counts.items() if c >= min_count]
    out.sort(key=lambda x: x["count"] * (x["median_favs"] + 1), reverse=True)
    return out[:n]


def audit(conn, keyword: str, title: str, tags: list[str]) -> dict:
    """Compare a listing's title/tags with what the keyword's top results use (Etsy: 13 tags, <=20 chars, title <=140)."""
    rows = _latest_rows(conn, keyword)
    freq = Counter(t.lower().strip() for r in rows for t in set(json.loads(r["tags"])) if t.strip())
    top = [t for t, _ in freq.most_common(30)]
    mine = {t.lower().strip() for t in tags}
    words = [w for w in title.lower().replace(",", " ").replace("|", " ").split() if len(w) > 2]
    return {
        "top_tag_coverage_pct": round(100 * sum(t in mine for t in top) / max(len(top), 1)),
        "missing_top_tags": [t for t in top[:15] if t not in mine],
        "unused_tag_slots": max(13 - len(mine), 0),
        "tags_over_20_chars": [t for t in tags if len(t) > 20],
        "title_length": len(title),
        "title_over_140": len(title) > 140,
        "repeated_title_words": sorted(w for w, c in Counter(words).items() if c > 1),
    }


def rank(api: Etsy, listing_id: int, keyword: str) -> int | None:
    """Position in the API's relevance sort (top 100). Approximate: Etsy's real search is personalised."""
    res = api.get("/listings/active", keywords=keyword, sort_on="score", limit=100).get("results", [])
    for i, l in enumerate(res, 1):
        if l["listing_id"] == listing_id:
            return i
    return None


def niche(conn, api: Etsy, keyword: str, snap_date: str, top_n: int = 20) -> dict:
    """Who takes the sales in a keyword's top results, and what their listings do (price, sale, photos, video)."""
    global Engine
    if Engine is None:
        from intel.server import Engine  # quick estimates, cached per day
    ids = [r["listing_id"] for r in _latest_rows(conn, keyword)[:top_n]]
    est = []
    for i in range(0, len(ids), 20):
        est += Engine(conn, api, snap_date).listings(ids[i:i + 20])
    media = {l["listing_id"]: l for l in api.get("/listings/batch", listing_ids=",".join(map(str, ids)),
                                                 includes="Images,Videos").get("results", [])}
    total = sum(e["est_sales_month"] for e in est) or 1
    by_shop: dict[int, float] = {}
    for e in est:
        by_shop[e["shop_id"]] = by_shop.get(e["shop_id"], 0) + e["est_sales_month"]
    stats = shop_stats(conn, api, list(by_shop), snap_date)
    shops = sorted(({"shop_name": stats[s]["shop_name"], "lifetime_sold": stats[s]["sold"],
                     "est_sales_month": round(v), "share_pct": round(100 * v / total)} for s, v in by_shop.items()),
                   key=lambda x: -x["share_pct"])
    listings = []
    for e in sorted(est, key=lambda x: -x["est_sales_month"]):
        m = media.get(e["listing_id"], {})
        listings.append({**{k: e.get(k) for k in ("listing_id", "title", "est_sales_month", "est_revenue_usd_month",
                                                  "price", "sale_price", "discount_pct", "age_days", "reviews", "tags")},
                         "shop": stats.get(e["shop_id"], {}).get("shop_name"),
                         "images": len(m.get("images") or []), "has_video": bool(m.get("videos"))})
    return {"keyword": keyword, "top_n": len(listings), "est_sales_month_top": round(total),
            "shops": shops, "listings": listings,
            "pct_with_video": round(100 * sum(l["has_video"] for l in listings) / max(len(listings), 1)),
            "median_images": statistics.median([l["images"] for l in listings]) if listings else 0}
