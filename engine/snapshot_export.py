"""Compact market snapshot for the cloud research routine (the intel DB lives on the Mac). Contains no secrets."""
import datetime as dt
import json
from pathlib import Path

from intel import estimate

OUT = Path(__file__).resolve().parent / "market" / "latest.json"


def export(conn, out: Path = OUT, top_n: int = 60, est=estimate.listing_monthly_est) -> dict:
    rows = []
    for shop in conn.execute("SELECT shop_id, shop_name FROM shops").fetchall():
        for lid, m in est(conn, shop["shop_id"]).items():
            l = conn.execute("SELECT title, url FROM listings WHERE listing_id=?", (lid,)).fetchone()
            s = conn.execute("SELECT price_amount, currency, review_count, num_favorers, tags FROM listing_snapshots WHERE listing_id=? "
                             "ORDER BY snap_date DESC LIMIT 1", (lid,)).fetchone()
            if not l or not s or m.revenue_est_usd is None:
                continue
            rows.append({"listing_id": lid, "shop": shop["shop_name"], "title": l["title"], "url": l["url"], "price": s["price_amount"],
                         "currency": s["currency"], "review_count": s["review_count"], "favorers": s["num_favorers"],
                         "tags": (s["tags"] or "").split(","), "est_sales_month": round(m.sales_est, 1),
                         "est_revenue_usd": round(m.revenue_est_usd, 2), "basis": m.basis})
    rows.sort(key=lambda r: r["est_revenue_usd"], reverse=True)
    total = sum(r["est_revenue_usd"] for r in rows) or 1
    by_shop: dict[str, float] = {}
    for r in rows:
        by_shop[r["shop"]] = by_shop.get(r["shop"], 0) + r["est_revenue_usd"]
    shops = [{"shop": k, "est_revenue_usd": round(v, 2), "share": round(v / total, 2)} for k, v in sorted(by_shop.items(), key=lambda kv: -kv[1])]
    data = {"generated": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "note": "revenue and sales are ESTIMATES",
            "listings": rows[:top_n], "shops": shops}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=1))
    return data


if __name__ == "__main__":
    from intel import config, db
    export(db.connect(config.load().db_path))
