import datetime as dt
import json

import pytest

from intel import estimate as E
from intel.db import connect

D0 = dt.date(2026, 11, 1)


def day(i):
    return (D0 + dt.timedelta(days=i)).isoformat()


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path / "t.db")
    c.execute("insert into shops values (1,'S','u',0)")
    return c


def snap(conn, i, sold, reviews_total, listings, status="ok", rates=None, sale=None):
    """listings: {lid: (views, favs, reviews, price_usd)}"""
    rid = conn.execute("insert into runs(job,status) values ('snapshot',?)", (status,)).lastrowid
    conn.execute("insert or replace into fx values (?,?)", (day(i), json.dumps(rates or {"USD": 1.0, "NZD": 1.82})))
    conn.execute("insert into shop_snapshots values (1,?,?,?,0,?,?)", (day(i), sold, reviews_total, len(listings), rid))
    for lid, (v, f, r, p) in listings.items():
        conn.execute("insert or replace into listings values (?,1,?,?,?,?)",
                     (lid, f"L{lid}", int(dt.datetime(2026, 1, 1).timestamp()), "u", None))
        conn.execute("insert into listing_snapshots (listing_id, snap_date, price_amount, currency, views, num_favorers, review_count, tags, run_id) values (?,?,?,?,?,?,?,?,?)",
                     (lid, day(i), p, "USD", v, f, r, "[]", rid))
        if sale and lid in sale:
            conn.execute("update listing_snapshots set sale_amount=?, discount_pct=? where listing_id=? and snap_date=?",
                         (p * (100 - sale[lid]) / 100, sale[lid], lid, day(i)))
    conn.commit()


def test_ratio_allocation(conn):
    snap(conn, 0, 1000, 50, {1: (0, 0, 5, 15), 2: (0, 0, 45, 15)})
    est = E.listing_lifetime_est(conn, 1, day(0))
    assert est[1] == pytest.approx(100)
    assert est[2] == pytest.approx(900)


def test_zero_review_listings_share_residual_by_favs(conn):
    snap(conn, 0, 1000, 50, {1: (0, 0, 40, 15), 2: (0, 30, 0, 15), 3: (0, 10, 0, 15)})
    est = E.listing_lifetime_est(conn, 1, day(0))
    assert est[1] == pytest.approx(800)
    assert est[2] == pytest.approx(150)
    assert est[3] == pytest.approx(50)


def test_daily_allocation_sums_to_shop_delta(conn):
    snap(conn, 0, 100, 10, {1: (10, 1, 1, 15), 2: (10, 1, 1, 15)})
    snap(conn, 1, 112, 10, {1: (40, 2, 1, 15), 2: (20, 1, 1, 15)})
    est = E.listing_daily_est(conn, 1, day(1))
    assert sum(est.values()) == pytest.approx(12)
    assert est[1] > est[2]


def test_zero_signal_day_splits_by_favourites(conn):
    snap(conn, 0, 100, 10, {1: (10, 30, 1, 15), 2: (10, 10, 1, 15)})
    snap(conn, 1, 108, 10, {1: (10, 30, 1, 15), 2: (10, 10, 1, 15)})
    est = E.listing_daily_est(conn, 1, day(1))
    assert est == {1: pytest.approx(6), 2: pytest.approx(2)}


def test_missing_listing_excluded_no_negative(conn):
    snap(conn, 0, 100, 10, {1: (10, 1, 1, 15), 2: (500, 50, 5, 15)})
    snap(conn, 1, 104, 10, {1: (20, 1, 1, 15), 3: (5, 0, 0, 15)})
    est = E.listing_daily_est(conn, 1, day(1))
    assert 2 not in est
    assert all(v >= 0 for v in est.values())
    assert sum(est.values()) == pytest.approx(4)


def test_shop_counter_drop_clamped_to_zero(conn):
    snap(conn, 0, 100, 10, {1: (10, 1, 1, 15)})
    snap(conn, 1, 97, 10, {1: (20, 1, 1, 15)})
    rows = E.shop_daily_sales(conn, 1)
    assert [(r.date, r.sales) for r in rows] == [(day(1), 0)]
    assert E.listing_daily_est(conn, 1, day(1)) == {1: 0}


def test_gap_of_3_days_interpolated(conn):
    snap(conn, 0, 100, 10, {1: (10, 1, 1, 15)})
    snap(conn, 3, 110, 10, {1: (10, 1, 1, 15)})
    rows = E.shop_daily_sales(conn, 1)
    assert [(r.date, r.sales, r.interpolated) for r in rows] == [
        (day(1), 3, True), (day(2), 3, True), (day(3), 4, True)]


def test_failed_snapshot_ignored(conn):
    snap(conn, 0, 100, 10, {1: (10, 1, 1, 15)})
    snap(conn, 1, 999, 10, {1: (10, 1, 1, 15)}, status="failed")
    snap(conn, 2, 102, 10, {1: (10, 1, 1, 15)})
    assert sum(r.sales for r in E.shop_daily_sales(conn, 1)) == 2


def test_monthly_basis_switches_at_30_days(conn):
    snap(conn, 0, 100, 10, {1: (10, 1, 10, 15)})
    assert E.listing_monthly_est(conn, 1)[1].basis == "lifetime"
    for i in range(1, 31):
        snap(conn, i, 100 + i, 10, {1: (10 + i, 1, 10, 15)})
    m = E.listing_monthly_est(conn, 1)[1]
    assert m.basis == "tracked"
    assert m.sales_est == pytest.approx(30)


def test_revenue_converted_nzd(conn):
    snap(conn, 0, 100, 10, {1: (10, 1, 10, 15)})
    m = E.listing_monthly_est(conn, 1)[1]
    assert m.revenue_est_usd == pytest.approx(m.sales_est * 15)
    assert m.revenue_est_nzd == pytest.approx(m.sales_est * 27.30)


def test_non_usd_price_converted(conn):
    snap(conn, 0, 100, 10, {1: (10, 1, 10, 27.30)}, rates={"USD": 1.0, "NZD": 1.82})
    conn.execute("update listing_snapshots set currency='NZD'")
    m = E.listing_monthly_est(conn, 1)[1]
    assert m.revenue_est_usd == pytest.approx(m.sales_est * 15)


def test_zero_review_listing_uses_sales_per_fav_not_whole_residual(conn):
    """Live bug: residual from retired listings was dumped on a new 0-review listing (10k sales/mo)."""
    # shop sold 10_000 lifetime, 100 reviews -> ratio 100. Active reviewed listing: 10 reviews -> 1000 sales, 100 favs.
    # Retired listings account for the other ~9000 sales. New listing: 0 reviews, 5 favs -> 5 * (1000/100) = 50.
    snap(conn, 0, 10_000, 100, {1: (1000, 100, 10, 15), 2: (50, 5, 0, 15)})
    est = E.listing_lifetime_est(conn, 1, day(0))
    assert est[1] == pytest.approx(1000)
    assert est[2] == pytest.approx(50)


def test_revenue_uses_discounted_price(conn):
    snap(conn, 0, 100, 10, {1: (10, 1, 10, 20)}, sale={1: 50})
    m = E.listing_monthly_est(conn, 1)[1]
    assert m.revenue_est_usd == pytest.approx(m.sales_est * 10)


def test_tracked_revenue_uses_each_days_price(conn):
    """Sale on days 1-15 (50% off), full price days 16-30: revenue must follow each day's price."""
    snap(conn, 0, 100, 10, {1: (10, 1, 10, 20)})
    for i in range(1, 31):
        snap(conn, i, 100 + i, 10, {1: (10 + i, 1, 10, 20)}, sale={1: 50} if i <= 15 else None)
    m = E.listing_monthly_est(conn, 1)[1]
    assert m.basis == "tracked"
    assert m.revenue_est_usd == pytest.approx(15 * 10 + 15 * 20)


def test_migration_adds_columns_to_existing_db(tmp_path):
    import sqlite3
    p = tmp_path / "old.db"
    old = sqlite3.connect(p)
    old.execute("create table listing_snapshots(listing_id INTEGER, snap_date TEXT, price_amount REAL, currency TEXT, views INTEGER, num_favorers INTEGER, review_count INTEGER, tags TEXT, run_id INTEGER, PRIMARY KEY(listing_id, snap_date))")
    old.commit(); old.close()
    c = connect(p)
    cols = {r[1] for r in c.execute("pragma table_info(listing_snapshots)")}
    assert {"sale_amount", "discount_pct"} <= cols


def test_zero_sold_shop_no_zero_division(conn):
    """Review: sold=0 -> ratio 0 -> per_fav 0 -> division by zero."""
    snap(conn, 0, 0, 10, {1: (10, 5, 3, 15), 2: (10, 4, 0, 15)})
    est = E.listing_lifetime_est(conn, 1, day(0))
    assert est == {1: 0, 2: 0}
