"""Etsy only serves offset 0 for other shops: listings via sort-union, reviews via time-window bisection."""
import json
from urllib.parse import parse_qs, urlparse

import pytest
import responses

from etsy.client import BASE, Etsy
from intel import snapshot


@pytest.fixture
def api(fake_keyring):
    fake_keyring[("etsy-automation", "etsy_shared_secret")] = "SEC"
    return Etsy("KEY", min_interval=0)


def q(req):
    return {k: v[0] for k, v in parse_qs(urlparse(req.url).query).items()}


@responses.activate
def test_reviews_bisected_by_time_until_under_100(api):
    all_ts = [1_700_000_000 + i for i in range(1, 251)]  # 250 reviews

    def cb(req):
        p = q(req)
        assert p.get("offset", "0") == "0"
        lo, hi = int(p["min_created"]), int(p["max_created"])
        inside = [t for t in all_ts if lo <= t <= hi]
        res = [{"listing_id": 1, "rating": 5, "review": "", "create_timestamp": t} for t in sorted(inside, reverse=True)[:100]]
        return 200, {}, json.dumps({"count": len(inside), "results": res})

    responses.add_callback(responses.GET, BASE + "/shops/1/reviews", callback=cb)
    got = snapshot.reviews_windowed(api, 1, 0, 1_700_000_300)
    assert sorted(r["create_timestamp"] for r in got) == all_ts


@responses.activate
def test_listings_union_of_sort_orders_when_over_100(api):
    ids = list(range(1, 151))

    def cb(req):
        p = q(req)
        assert p.get("offset", "0") == "0"
        order = sorted(ids, reverse=p.get("sort_order") == "desc")
        return 200, {}, json.dumps({"count": 150, "results": [{"listing_id": i} for i in order[:100]]})

    responses.add_callback(responses.GET, BASE + "/shops/1/listings/active", callback=cb)
    got, total = snapshot.active_listings(api, 1)
    assert total == 150 and {l["listing_id"] for l in got} == set(ids)


@responses.activate
def test_listings_single_call_when_under_100(api):
    responses.get(BASE + "/shops/1/listings/active", json={"count": 3, "results": [{"listing_id": i} for i in (1, 2, 3)]})
    got, total = snapshot.active_listings(api, 1)
    assert len(got) == 3 and len(responses.calls) == 1


@responses.activate
def test_bisection_terminates_when_etsy_ignores_tiny_timestamps(api):
    """Live: Etsy ignores min/max_created below real dates (min_created=1..1000 -> full count)."""
    all_ts = [1_700_000_000 + i for i in range(250)]
    calls = []

    def cb(req):
        p = q(req)
        lo, hi = int(p["min_created"]), int(p["max_created"])
        calls.append(lo)
        inside = all_ts if lo < 946_684_800 else [t for t in all_ts if lo <= t <= hi]
        res = [{"listing_id": 1, "rating": 5, "review": "", "create_timestamp": t} for t in sorted(inside, reverse=True)[:100]]
        return 200, {}, json.dumps({"count": len(inside), "results": res})

    responses.add_callback(responses.GET, BASE + "/shops/1/reviews", callback=cb)
    got = snapshot.reviews_windowed(api, 1, 0, 1_800_000_000)
    assert sorted(r["create_timestamp"] for r in got) == all_ts
    assert min(calls) >= snapshot.ETSY_EPOCH and len(calls) < 50


@responses.activate
def test_partial_listing_coverage_recorded_in_run(api, tmp_path):
    from intel.db import connect
    from tests.fixtures.factory import mock_shop
    conn = connect(tmp_path / "t.db")
    mock_shop(n_listings=150)
    responses.replace(responses.GET, BASE + "/shops/1/listings/active",
                      json={"count": 150, "results": [{"listing_id": i, "title": "t", "price": {"amount": 1, "divisor": 1, "currency_code": "USD"}} for i in range(100)]})
    snapshot.run(conn, api, ["TestShop"], "2026-11-22")
    assert "100/150 listings visible" in conn.execute("select error from runs").fetchone()[0]
