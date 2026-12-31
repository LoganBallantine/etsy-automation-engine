import json

from intel import db
from intel.estimate import MonthlyEst
from engine import snapshot_export as se


def seed(tmp_path):
    c = db.connect(tmp_path / "t.db")
    c.execute("INSERT INTO shops VALUES(1,'BigShop','u',0),(2,'Small','u',0)")
    for lid, sid, t in [(10, 1, "Budget A"), (11, 1, "Budget B"), (20, 2, "Tracker C")]:
        c.execute("INSERT INTO listings VALUES(?,?,?,?,?,?)", (lid, sid, t, 0, f"https://etsy.com/listing/{lid}", ""))
        c.execute("INSERT INTO listing_snapshots(listing_id,snap_date,price_amount,currency,views,num_favorers,review_count,tags) VALUES(?,?,?,?,?,?,?,?)",
                  (lid, "2026-12-01", 10.0, "USD", 100, 5, 7, "budget,paycheck"))
    c.commit()
    return c


def est(conn, shop_id):
    return {1: {10: MonthlyEst(300, 3000, 5000, 100, "tracked"), 11: MonthlyEst(100, 1000, 1600, 100, "tracked")},
            2: {20: MonthlyEst(50, 500, 800, 90, "tracked")}}[shop_id]


def test_export_has_top_listings_and_concentration(tmp_path):
    conn = seed(tmp_path)
    out = se.export(conn, tmp_path / "latest.json", est=est)
    top = out["listings"][0]
    assert top["listing_id"] == 10 and top["est_revenue_usd"] == 3000 and top["shop"] == "BigShop" and top["review_count"] == 7
    assert out["shops"][0]["share"] == 0.89 and out["shops"][0]["shop"] == "BigShop"


def test_export_under_2mb_and_clean(tmp_path):
    conn = seed(tmp_path)
    se.export(conn, tmp_path / "latest.json", est=est)
    raw = (tmp_path / "latest.json").read_text()
    assert len(raw) < 2_000_000
    for bad in ("TOKEN", "@gmail", "secret", "keystring"):
        assert bad.lower() not in raw.lower()
    assert json.loads(raw)["generated"]
