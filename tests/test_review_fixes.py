"""Final-review fixes: each test reproduces one finding."""
import datetime as dt
import json

import pytest
import requests
import responses

from etsy import auth
from etsy.client import BASE, Etsy, EtsyError
from intel import catchup, keywords as K, snapshot
from intel.db import connect
from tests.fixtures.factory import FX_URL, mock_shop


@pytest.fixture
def conn(tmp_path):
    return connect(tmp_path / "t.db")


@pytest.fixture
def api(fake_keyring):
    fake_keyring[(auth.SERVICE, "etsy_shared_secret")] = "SEC"
    e = Etsy("KEY", min_interval=0)
    e.sleep = lambda s: None
    return e


# I1: images come from /listings/batch, not includes= on findAllActiveListingsByShop
@responses.activate
def test_images_fetched_via_listings_batch(conn, api):
    mock_shop(n_listings=2)
    snapshot.run(conn, api, ["TestShop"], "2026-11-22")
    urls = dict(conn.execute("select listing_id, primary_image_url from listings").fetchall())
    assert urls == {1: "https://img/1.jpg", 2: "https://img/2.jpg"}
    active = [c.request.url for c in responses.calls if "/listings/active" in c.request.url]
    assert active and all("includes" not in u for u in active)


# I2: expired token alerts but competitor snapshot still runs
def test_auth_expired_still_snapshots(conn, monkeypatch):
    alerts, calls = [], []

    def expired(_):
        raise auth.AuthExpired("x")

    monkeypatch.setattr(auth, "access_token", expired)
    monkeypatch.setattr(catchup.snapshot, "run", lambda *a, **k: calls.append("snap") or snapshot.RunResult(1, {}))
    monkeypatch.setattr(catchup, "keywords_due", lambda *a: False)
    rc = catchup.run_daily(conn, None, "K", ["S"], dt.date(2026, 11, 23), alert=lambda s, b: alerts.append(b))
    assert calls == ["snap"]
    assert rc == 1 and "python -m intel auth" in alerts[0]


# I3a: FX outage falls back to last stored rates
@responses.activate
def test_fx_outage_uses_last_rates(conn, api):
    conn.execute("insert into fx values ('2026-11-21', ?)", (json.dumps({"USD": 1.0, "NZD": 1.7}),))
    mock_shop(n_listings=1)

    def down():
        raise requests.ConnectionError("frankfurter down")

    res = snapshot.run(conn, api, ["TestShop"], "2026-11-22", fx_fetch=down)
    assert conn.execute("select status from runs where run_id=?", (res.run_id,)).fetchone()[0] == "ok"
    assert json.loads(conn.execute("select rates_json from fx where snap_date='2026-11-22'").fetchone()[0])["NZD"] == 1.7


# I3b: one bad shop does not sink the others
@responses.activate
def test_one_bad_shop_others_saved(conn, api):
    mock_shop(n_listings=2)
    responses.get(BASE + "/shops", match=[responses.matchers.query_param_matcher({"shop_name": "GoneShop"})],
                  json={"count": 0, "results": []})
    res = snapshot.run(conn, api, ["GoneShop", "TestShop"], "2026-11-22")
    assert "GoneShop" in res.failed
    assert conn.execute("select count(*) from listing_snapshots").fetchone()[0] == 2
    assert conn.execute("select status from runs").fetchone()[0] == "ok"


def test_daily_alerts_on_partial_shop_failure(conn, monkeypatch):
    alerts = []
    monkeypatch.setattr(auth, "access_token", lambda k: "A")
    monkeypatch.setattr(catchup.snapshot, "run", lambda *a, **k: snapshot.RunResult(1, {"GoneShop": "Shop not found"}))
    monkeypatch.setattr(catchup, "keywords_due", lambda *a: False)
    assert catchup.run_daily(conn, None, "K", ["GoneShop"], dt.date(2026, 11, 23), alert=lambda s, b: alerts.append(b)) == 1
    assert "GoneShop" in alerts[0]


# I4: unknown currency is excluded, never treated as USD
def test_unknown_currency_excluded_from_keyword_price(conn):
    conn.execute("insert into fx values ('2026-11-22', ?)", (json.dumps({"USD": 1.0, "NZD": 2.0}),))
    for rank, (price, cur) in enumerate([(10, "USD"), (20, "USD"), (1500, "XYZ")], 1):
        conn.execute("insert into keyword_results values ('k','2026-11-22',?,?,1,?,?,0,0,0,'[]',3)", (rank, rank, price, cur))
    assert K.summary(conn, "k").median_price_usd == pytest.approx(15)


@responses.activate
def test_fx_fetch_requests_all_currencies():
    responses.get(FX_URL, json={"base": "USD", "rates": {"JPY": 150.0}})
    rates = snapshot.fetch_fx()
    assert rates["JPY"] == 150.0 and "to=" not in responses.calls[0].request.url


# I5: discovered keywords live in a gitignored file, total capped by opportunity
def test_discovered_keywords_capped_and_separate(conn, tmp_path):
    base, disc = tmp_path / "keywords.txt", tmp_path / "keywords.discovered.txt"
    base.write_text("budget spreadsheet\n")
    tags = json.dumps([f"tag {i}" for i in range(10)])
    for rank in range(1, 4):
        conn.execute("insert into keyword_results values ('budget spreadsheet','2026-11-22',?,?,1,10,'USD',1,0,0,?,5)", (rank, rank, tags))
    K.discover(conn, min_count=3, path=base, discovered_path=disc, max_new=20, max_total=4)
    assert base.read_text() == "budget spreadsheet\n"
    assert len(K.load(disc)) == 4
    assert K.active(base, disc) == ["budget spreadsheet"] + K.load(disc)


# M2: pair format without a stored secret fails loudly
def test_pair_without_secret_raises(fake_keyring):
    with pytest.raises(EtsyError, match="shared secret"):
        Etsy("KEY", api_key_format="pair")


# M4: network blips are retried
@responses.activate
def test_connection_error_retried(api):
    url = BASE + "/shops/1"
    responses.get(url, body=requests.ConnectionError("blip"))
    responses.get(url, json={"ok": True})
    assert api.get("/shops/1") == {"ok": True}
