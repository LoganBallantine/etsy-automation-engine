"""Shop / listing reports. Every estimated field name contains 'est'."""
import datetime as dt

from intel import estimate as E


def shop_id(conn, name: str) -> int:
    r = conn.execute("SELECT shop_id FROM shops WHERE lower(shop_name)=lower(?)", (name,)).fetchone()
    if not r:
        raise SystemExit(f"Shop '{name}' not tracked yet: add to TRACKED_SHOPS and run `python -m intel snapshot`")
    return r[0]


def _sum_last(rows: list[E.DayRow], days: int) -> int:
    if not rows:
        return 0
    cutoff = dt.date.fromisoformat(rows[-1].date) - dt.timedelta(days=days)
    return sum(r.sales for r in rows if dt.date.fromisoformat(r.date) > cutoff)


def shop_report(conn, name: str) -> dict:
    sid = shop_id(conn, name)
    snaps = E.ok_snapshots(conn, sid)
    last = snaps[-1]
    daily = E.shop_daily_sales(conn, sid)
    monthly = E.listing_monthly_est(conn, sid)
    return {
        "shop": name,
        "lifetime_sales": last["transaction_sold_count"],
        "tracked_days": len(daily),
        "sales_last_7d": _sum_last(daily, 7),
        "sales_last_30d": _sum_last(daily, 30),
        "listing_count": last["listing_active_count"],
        "reviews": last["review_count"],
        "sales_per_review": round((last["transaction_sold_count"] or 0) / max(last["review_count"] or 0, 1), 2),
        "monthly_sales_est": round(sum(m.sales_est for m in monthly.values()), 1),
        "revenue_est_usd_month": round(sum(m.revenue_est_usd or 0 for m in monthly.values()), 2),
        "revenue_est_nzd_month": round(sum(m.revenue_est_nzd or 0 for m in monthly.values()), 2),
    }


SORT = {"sales": "sales_est_month", "revenue": "revenue_est_usd_month", "age": "age_days", "favs": "favs"}


def top(conn, name: str, by: str = "revenue", n: int = 20) -> list[dict]:
    sid = shop_id(conn, name)
    last = E.ok_snapshots(conn, sid)[-1]["snap_date"]
    rows = []
    for lid, m in E.listing_monthly_est(conn, sid).items():
        r = conn.execute("SELECT l.title, l.url, ls.* FROM listings l JOIN listing_snapshots ls USING(listing_id) "
                         "WHERE listing_id=? AND snap_date=?", (lid, last)).fetchone()
        rows.append({"listing_id": lid, "title": r["title"], "age_days": m.age_days,
                     "price": f"{r['price_amount']:.2f} {r['currency']}", "views": r["views"],
                     "favs": r["num_favorers"], "reviews": r["review_count"],
                     "sales_est_month": round(m.sales_est, 1), "revenue_est_usd_month": None if m.revenue_est_usd is None else round(m.revenue_est_usd, 2),
                     "revenue_est_nzd_month": None if m.revenue_est_nzd is None else round(m.revenue_est_nzd, 2), "basis": m.basis, "url": r["url"]})
    rows.sort(key=lambda x: (x[SORT[by]] or 0), reverse=True)
    return rows[:n]


def deltas(conn, name: str, days: int = 7) -> dict:
    sid = shop_id(conn, name)
    daily = E.shop_daily_sales(conn, sid)[-days:]
    snaps = [s["snap_date"] for s in E.ok_snapshots(conn, sid)][-days:]
    movers: dict[int, float] = {}
    for d in snaps:
        for lid, v in E.listing_daily_est(conn, sid, d).items():
            movers[lid] = movers.get(lid, 0) + v
    titles = dict(conn.execute("SELECT listing_id, title FROM listings WHERE shop_id=?", (sid,)).fetchall())
    top_movers = sorted(movers.items(), key=lambda kv: kv[1], reverse=True)[:10]
    return {"daily_exact": [vars(r) for r in daily],
            "top_movers_est": [{"listing_id": l, "title": titles.get(l), "sales_est": round(v, 1)} for l, v in top_movers]}


def table(rows: list[dict], cols: list[str] | None = None) -> str:
    if not rows:
        return "(no rows)"
    cols = cols or [c for c in rows[0] if c != "url"]
    cells = [[str(r.get(c, ""))[:50] for c in cols] for r in rows]
    w = [max(len(c), *(len(row[i]) for row in cells)) for i, c in enumerate(cols)]
    line = lambda vals: "  ".join(v.ljust(w[i]) for i, v in enumerate(vals))
    return "\n".join([line(cols), line(["-" * x for x in w])] + [line(r) for r in cells])
