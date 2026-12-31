import json

import pytest
import responses

from etsy.client import BASE, Etsy
from intel import market
from intel.db import connect

SNAP = "2026-11-23"


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path / "t.db")
    c.execute("insert into fx values (?,?)", (SNAP, json.dumps({"USD": 1.0})))
    return c


@pytest.fixture
def api(fake_keyring):
    fake_keyring[("etsy-automation", "etsy_shared_secret")] = "SEC"
    return Etsy("KEY", min_interval=0)


def kw_row(conn, kw, rank, lid, shop, price=10.0, favs=5, tags=()):
    conn.execute("insert into keyword_results values (?,?,?,?,?,?,'USD',?,0,1700000000,?,500)",
                 (kw, SNAP, rank, lid, shop, price, favs, json.dumps(list(tags))))


def mock_shops(sold_by_id):
    for sid, sold in sold_by_id.items():
        responses.get(BASE + f"/shops/{sid}", json={"shop_id": sid, "shop_name": f"S{sid}", "transaction_sold_count": sold,
                                                     "review_count": sold // 10, "listing_active_count": 20, "create_date": 1})


@responses.activate
def test_top_sellers_ranked_by_sold(conn, api):
    for rank, (lid, shop) in enumerate([(1, 7), (2, 8), (3, 8), (4, 9)], 1):
        kw_row(conn, "budget", rank, lid, shop)
    mock_shops({7: 500, 8: 90_000, 9: 3_000})
    rows = market.top_sellers(conn, api, "budget", SNAP)
    assert [r["shop_name"] for r in rows] == ["S8", "S9", "S7"]
    assert rows[0]["listings_in_top100"] == 2 and rows[0]["sales_per_review"] == 10.0


@responses.activate
def test_shop_stats_fetched_once_per_day(conn, api):
    kw_row(conn, "budget", 1, 1, 7)
    mock_shops({7: 500})
    market.top_sellers(conn, api, "budget", SNAP)
    market.top_sellers(conn, api, "budget", SNAP)
    assert len(responses.calls) == 1


def test_longtail_pairs_counted(conn):
    tags = ["budget planner", "excel", "monthly budget"]
    for i in range(1, 5):
        kw_row(conn, "budget", i, i, 7, favs=10 * i, tags=tags)
    kw_row(conn, "budget", 5, 5, 7, tags=["rare tag phrase"])
    got = {r["phrase"]: r["count"] for r in market.longtail(conn, "budget")}
    assert got["budget planner"] == 4
    assert got["budget planner + monthly budget"] == 4
    assert "rare tag phrase" not in got and "excel" not in got  # min 3; single words only inside pairs


def test_audit_flags_missing_top_tags(conn):
    for i in range(1, 6):
        kw_row(conn, "budget", i, i, 7, tags=["budget spreadsheet", "google sheets budget", "paycheck budget"])
    a = market.audit(conn, "budget", title="Budget Budget Spreadsheet", tags=["budget spreadsheet", "a tag that is far too long"])
    assert "google sheets budget" in a["missing_top_tags"]
    assert a["unused_tag_slots"] == 11
    assert a["tags_over_20_chars"] == ["a tag that is far too long"]
    assert a["repeated_title_words"] == ["budget"]
    assert 0 < a["top_tag_coverage_pct"] < 100


@responses.activate
def test_rank_found_and_not_found(api):
    responses.get(BASE + "/listings/active", json={"count": 3, "results": [{"listing_id": i} for i in (9, 42, 7)]})
    assert market.rank(api, 42, "budget") == 2
    assert market.rank(api, 1, "budget") is None


def test_niche_sales_share_and_listing_specs(conn, monkeypatch):
    for rank, (lid, shop) in enumerate([(1, 7), (2, 7), (3, 8)], 1):
        kw_row(conn, "budget", rank, lid, shop)

    class FakeEngine:
        def __init__(self, *a):
            pass

        def listings(self, ids):
            est = {1: 60, 2: 30, 3: 10}
            return [{"listing_id": i, "shop_id": 7 if i < 3 else 8, "title": f"T{i}", "est_sales_month": est[i],
                     "est_revenue_usd_month": est[i] * 5, "price": 10, "sale_price": 5, "discount_pct": 50,
                     "age_days": 100, "tags": ["a"], "reviews": 3} for i in ids]

    monkeypatch.setattr(market, "Engine", FakeEngine)

    class FakeApi:
        def get(self, path, **kw):
            return {"results": [{"listing_id": i, "images": [{}] * (i + 4), "videos": [{}] if i == 1 else []} for i in (1, 2, 3)]}

    monkeypatch.setattr(market, "shop_stats", lambda conn, api, ids, d: {7: {"shop_name": "Big", "sold": 9000}, 8: {"shop_name": "Small", "sold": 50}})
    n = market.niche(conn, FakeApi(), "budget", SNAP)
    assert n["shops"][0]["shop_name"] == "Big" and n["shops"][0]["share_pct"] == 90
    top = n["listings"][0]
    assert top["images"] == 5 and top["has_video"] is True and top["discount_pct"] == 50
    assert n["pct_with_video"] == 33
