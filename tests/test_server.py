import json
import threading
import urllib.error
import urllib.request

import pytest
import responses

from etsy.client import BASE, Etsy
from intel import server
from intel.db import connect
from tests.fixtures.factory import buyer_price, listing

TODAY = "2026-11-23"


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path / "t.db")
    c.execute("insert into fx values (?,?)", (TODAY, json.dumps({"USD": 1.0, "NZD": 2.0})))
    return c


@pytest.fixture
def api(fake_keyring):
    fake_keyring[("etsy-automation", "etsy_shared_secret")] = "SEC"
    return Etsy("KEY", min_interval=0)


def mock_untracked(ids, shop_id=9, review_count=20, sold=1000, reviews_total=100):
    def batch(req):
        from urllib.parse import parse_qs, urlparse
        q = parse_qs(urlparse(req.url).query)
        out = []
        for i in q["listing_ids"][0].split(","):
            l = listing(int(i), shop_id, created=1_700_000_000)
            l["buyer_price"] = buyer_price(1000, 50)
            out.append(l)
        return 200, {}, json.dumps({"count": len(out), "results": out})
    responses.add_callback(responses.GET, BASE + "/listings/batch", callback=batch)
    responses.get(BASE + f"/shops/{shop_id}", json={"shop_id": shop_id, "shop_name": "Other", "transaction_sold_count": sold,
                                                   "review_count": reviews_total, "listing_active_count": 5, "create_date": 1})
    for i in ids:
        responses.get(BASE + f"/listings/{i}/reviews", json={"count": review_count, "results": []})


@responses.activate
def test_listing_quick_estimate_uses_review_count_only(conn, api, monkeypatch):
    monkeypatch.setattr(server.time, "time", lambda: 1_800_000_000)
    mock_untracked([5])
    e = server.Engine(conn, api, TODAY)
    r = e.listing(5)
    assert not any("/shops/9/reviews" in c.request.url for c in responses.calls)
    assert r["reviews"] == 20 and r["sales_per_review"] == 10.0
    assert r["est_lifetime_sales"] == 200
    assert r["sale_price"] == 5.0 and r["discount_pct"] == 50
    assert r["est_revenue_usd_month"] == pytest.approx(r["est_sales_month"] * 5.0, rel=0.01)


@responses.activate
def test_listings_batch_cached_second_call_no_api(conn, api):
    mock_untracked([1, 2, 3])
    e = server.Engine(conn, api, TODAY)
    first = e.listings([1, 2, 3])
    n = len(responses.calls)
    second = server.Engine(conn, api, TODAY).listings([1, 2, 3])
    assert len(responses.calls) == n and first == second and len(first) == 3


def _serve(engine_factory, tok):
    srv = server.make_server(engine_factory, tok, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_binds_localhost_only():
    srv = server.make_server(lambda: None, "t", port=0)
    try:
        assert srv.server_address[0] == "127.0.0.1"
    finally:
        srv.server_close()


def test_requires_token():
    class Stub:
        def listing(self, lid):
            return {"listing_id": lid}
    srv = _serve(lambda: Stub(), "secret-token")
    url = f"http://127.0.0.1:{srv.server_address[1]}/listing/5"
    try:
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(url)
        assert e.value.code == 401
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(urllib.request.Request(url, headers={"X-Intel-Token": "wrong"}))
        assert e.value.code == 401
        ok = urllib.request.urlopen(urllib.request.Request(url, headers={"X-Intel-Token": "secret-token"}))
        assert json.loads(ok.read()) == {"listing_id": 5}
    finally:
        srv.shutdown(); srv.server_close()


def test_rejects_bad_ids():
    srv = _serve(lambda: None, "t")
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/listings?ids=1,abc", headers={"X-Intel-Token": "t"})
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req)
        assert e.value.code == 400
    finally:
        srv.shutdown(); srv.server_close()


@responses.activate
def test_missing_listing_returns_none_and_is_negative_cached(conn, api):
    responses.get(BASE + "/listings/batch", json={"count": 0, "results": []})
    e = server.Engine(conn, api, TODAY)
    assert e.listing(999) is None
    n = len(responses.calls)
    assert server.Engine(conn, api, TODAY).listing(999) is None
    assert len(responses.calls) == n


def test_missing_listing_http_404():
    class Stub:
        def listing(self, lid):
            return None
    srv = _serve(lambda: Stub(), "t")
    try:
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/listing/9", headers={"X-Intel-Token": "t"}))
        assert e.value.code == 404
    finally:
        srv.shutdown(); srv.server_close()


@responses.activate
def test_review_lookups_capped_per_request(conn, api):
    ids = list(range(1, 41))
    mock_untracked(ids)
    got = server.Engine(conn, api, TODAY).listings(ids)
    review_calls = [c for c in responses.calls if c.request.url.split("?")[0].endswith("/reviews")]
    assert len(review_calls) == 2 * server.MAX_NEW_PER_REQUEST and len(got) == server.MAX_NEW_PER_REQUEST  # lifetime + 30-day count


def test_server_is_threaded():
    srv = server.make_server(lambda: None, "t", port=0)
    try:
        import socketserver
        assert isinstance(srv, socketserver.ThreadingMixIn)
    finally:
        srv.server_close()


def mock_recent_reviews(path, count):
    def cb(req):
        from urllib.parse import parse_qs, urlparse
        q = parse_qs(urlparse(req.url).query)
        assert int(q["min_created"][0]) > 1_700_000_000  # real 30-day window, never near zero
        return 200, {}, json.dumps({"count": count, "results": []})
    responses.add_callback(responses.GET, BASE + path, callback=cb)


@responses.activate
def test_untracked_shop_monthly_from_recent_reviews(conn, api, monkeypatch):
    monkeypatch.setattr(server.time, "time", lambda: 1_800_000_000)
    responses.get(BASE + "/shops", json={"count": 1, "results": [{"shop_id": 9, "shop_name": "Other"}]})
    responses.get(BASE + "/shops/9", json={"shop_id": 9, "shop_name": "Other", "transaction_sold_count": 12_000,
                                          "review_count": 1_000, "listing_active_count": 3, "create_date": 1_800_000_000 - 365 * 86400,
                                          "review_average": 4.8})
    mock_recent_reviews("/shops/9/reviews", 50)
    responses.get(BASE + "/shops/9/listings/active", json={"count": 3, "results": [{"listing_id": i} for i in (1, 2, 3)]})

    def batch(req):
        out = []
        for i, cents in ((1, 1000), (2, 2000), (3, 3000)):
            l = listing(i, 9, price=cents)
            l["buyer_price"] = buyer_price(cents, 50)
            out.append(l)
        return 200, {}, json.dumps({"count": 3, "results": out})
    responses.add_callback(responses.GET, BASE + "/listings/batch", callback=batch)
    r = server.Engine(conn, api, TODAY).shop("Other")
    assert r["est_sales_month"] == 600            # 50 reviews in 30d x 12 sales/review
    assert r["median_realised_price_usd"] == 10.0 # 50% off median 20
    assert r["est_revenue_usd_month"] == 6000
    assert r["lifetime_avg_sales_month"] == pytest.approx(12_000 / (365 / 30.4), rel=0.01)
    assert r["rating"] == 4.8


@responses.activate
def test_listing_adds_recent_estimate_photos_video_and_shop(conn, api, monkeypatch):
    monkeypatch.setattr(server.time, "time", lambda: 1_800_000_000)
    mock_untracked([5])
    responses.replace(responses.GET, BASE + "/listings/5/reviews", json={"count": 20, "results": []})
    mock_recent_reviews("/listings/5/reviews", 3)  # second registration answers the 30-day query
    r = server.Engine(conn, api, TODAY).listing(5)
    assert r["est_sales_month_recent"] == 30       # 3 recent reviews x 10 sales/review
    assert r["images"] == 1 and r["has_video"] is False
    assert r["shop_name"] == "Other" and r["shop_lifetime_sales"] == 1000


@responses.activate
def test_listings_reports_pending_beyond_cap(conn, api):
    ids = list(range(1, 31))
    mock_untracked(ids)
    e = server.Engine(conn, api, TODAY)
    got = e.listings(ids)
    assert len(got) == server.MAX_NEW_PER_REQUEST
    assert e.pending == ids[server.MAX_NEW_PER_REQUEST:]
    e2 = server.Engine(conn, api, TODAY)
    e2.listings(ids)
    assert e2.pending == ids[2 * server.MAX_NEW_PER_REQUEST:]


def test_http_listings_includes_pending():
    class Stub:
        pending = [7, 8]
        def listings(self, ids):
            return [{"listing_id": 1}]
    srv = _serve(lambda: Stub(), "t")
    try:
        r = urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/listings?ids=1,7,8", headers={"X-Intel-Token": "t"}))
        assert json.loads(r.read()) == {"results": [{"listing_id": 1}], "pending": [7, 8]}
    finally:
        srv.shutdown(); srv.server_close()
