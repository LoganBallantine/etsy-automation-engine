import pytest
import responses

from etsy.client import Etsy, EtsyError
from intel.db import connect
from intel.snapshot import run
from tests.fixtures.factory import mock_shop, review


@pytest.fixture
def api(fake_keyring):
    fake_keyring[("etsy-automation", "etsy_shared_secret")] = "SEC"
    return Etsy("KEY", min_interval=0)


@pytest.fixture
def conn(tmp_path):
    return connect(tmp_path / "t.db")


@responses.activate
def test_snapshot_writes_all_236_listings(api, conn):
    mock_shop(n_listings=236)
    run(conn, api, ["TestShop"], "2026-11-22")
    assert conn.execute("select count(*) from listing_snapshots").fetchone()[0] == 236
    s = conn.execute("select * from shop_snapshots").fetchone()
    assert s["transaction_sold_count"] == 1000 and s["listing_active_count"] == 236


@responses.activate
def test_review_counts_per_listing(api, conn):
    mock_shop(n_listings=2, reviews=[review(1, ts=1_700_000_001), review(1, ts=1_700_000_002), review(1, ts=1_700_000_003)])
    run(conn, api, ["TestShop"], "2026-11-22")
    counts = dict(conn.execute("select listing_id, review_count from listing_snapshots").fetchall())
    assert counts == {1: 3, 2: 0}
    assert conn.execute("select count(*) from reviews").fetchone()[0] == 3


@responses.activate
def test_failed_midway_leaves_no_rows_and_run_failed(api, conn):
    mock_shop(n_listings=236, fail_on_sort="price")
    with pytest.raises(RuntimeError, match="all shops failed"):
        run(conn, api, ["TestShop"], "2026-11-22")
    assert conn.execute("select count(*) from listing_snapshots").fetchone()[0] == 0
    assert conn.execute("select count(*) from shop_snapshots").fetchone()[0] == 0
    assert conn.execute("select status from runs").fetchone()[0] == "failed"


@responses.activate
def test_rerun_same_day_replaces(api, conn):
    mock_shop(n_listings=3)
    run(conn, api, ["TestShop"], "2026-11-22")
    run(conn, api, ["TestShop"], "2026-11-22")
    assert conn.execute("select count(*) from listing_snapshots").fetchone()[0] == 3
    assert [r[0] for r in conn.execute("select status from runs")] == ["ok", "ok"]


@responses.activate
def test_fx_and_prices_stored(api, conn):
    mock_shop(n_listings=1)
    run(conn, api, ["TestShop"], "2026-11-22")
    assert "NZD" in conn.execute("select rates_json from fx").fetchone()[0]
    assert conn.execute("select price_amount, currency from listing_snapshots").fetchone()[:] == (15.0, "USD")


@responses.activate
def test_reviews_fetched_incrementally_counts_from_db(api, conn):
    from tests.fixtures.factory import review
    mock_shop(n_listings=2, reviews=[review(1, ts=1_700_000_001), review(1, ts=1_700_000_002)])
    run(conn, api, ["TestShop"], "2026-11-22")
    conn.execute("update runs set started_ts=?", (1_700_100_000,))
    conn.commit()
    responses.reset()
    mock_shop(n_listings=2, reviews=[review(2, ts=1_700_100_500)])  # API returns only the new review
    run(conn, api, ["TestShop"], "2026-11-23")
    reqs = [c.request.url for c in responses.calls if "/reviews" in c.request.url]
    assert "min_created=1699927200" in reqs[0]  # previous snapshot start minus 2-day overlap
    counts = dict(conn.execute("select listing_id, review_count from listing_snapshots where snap_date='2026-11-23'").fetchall())
    assert counts == {1: 2, 2: 1}


@responses.activate
def test_praise_text_not_stored_counts_kept(api, conn):
    from tests.fixtures.factory import review
    mock_shop(n_listings=1, reviews=[review(1, 5, "Love it, so pretty!", ts=1_700_000_001),
                                     review(1, 5, "Great. I wish it had a weekly tab.", ts=1_700_000_002),
                                     review(1, 3, "It's ok.", ts=1_700_000_003)])
    run(conn, api, ["TestShop"], "2026-11-22")
    texts = [r[0] for r in conn.execute("select review from reviews order by created_ts")]
    assert texts == [None, "Great. I wish it had a weekly tab.", "It's ok."]
    assert conn.execute("select review_count from listing_snapshots").fetchone()[0] == 3


@responses.activate
def test_sale_price_stored_from_buyer_price(api, conn, monkeypatch):
    import intel.snapshot as S
    monkeypatch.setattr(S.time, "time", lambda: 1_800_000_000)
    mock_shop(n_listings=2, sale={1: 50})
    run(conn, api, ["TestShop"], "2026-11-22")
    rows = dict((r[0], (r[1], r[2])) for r in conn.execute("select listing_id, sale_amount, discount_pct from listing_snapshots"))
    assert rows == {1: (7.5, 50), 2: (None, None)}


def test_sale_of_open_ended_and_currency_mismatch():
    from intel.snapshot import sale_of
    open_ended = {"buyer_price": {"has_discount": True, "discount_start_epoch": None, "discount_end_epoch": None,
                                  "discount_percentage": 20,
                                  "discounted_price": {"amount": 800, "divisor": 100, "currency_code": "USD"}},
                  "price": {"amount": 1000, "divisor": 100, "currency_code": "USD"}}
    assert sale_of(open_ended, now=1_800_000_000) == (8.0, 20)
    mismatch = {**open_ended, "price": {"amount": 1000, "divisor": 100, "currency_code": "NZD"}}
    assert sale_of(mismatch, now=1_800_000_000) == (None, None)
