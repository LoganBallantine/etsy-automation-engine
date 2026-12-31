import datetime as dt

import pytest

from intel import trends
from intel.db import connect


@pytest.fixture
def conn(tmp_path):
    return connect(tmp_path / "t.db")


def weekly(month_value):
    """Two years of weekly points: value depends on month."""
    start = dt.date(2024, 1, 1)
    return [((start + dt.timedelta(weeks=i)).isoformat(), month_value((start + dt.timedelta(weeks=i)).month)) for i in range(104)]


def test_by_month_average(conn):
    pts = weekly(lambda m: 100 if m == 1 else 20)
    s = trends.seasonality(conn, "budget", fetch=lambda kw, geo: pts, today=dt.date(2026, 1, 1))
    assert s["by_month"][1] == pytest.approx(100)
    assert s["by_month"][7] == pytest.approx(20)
    assert s["peak_months"][0] == 1


def test_cache_hit_within_7_days(conn):
    calls = []
    f = lambda kw, geo: calls.append(kw) or weekly(lambda m: 50)
    trends.seasonality(conn, "budget", fetch=f, today=dt.date(2026, 1, 1))
    trends.seasonality(conn, "budget", fetch=f, today=dt.date(2026, 1, 5))
    trends.seasonality(conn, "budget", fetch=f, today=dt.date(2026, 1, 9))
    assert calls == ["budget", "budget"]


def test_fetch_failure_returns_none(conn):
    def boom(kw, geo):
        raise RuntimeError("429 from Google")
    assert trends.seasonality(conn, "budget", fetch=boom, today=dt.date(2026, 1, 1)) is None


def test_trend_12m_pct(conn):
    pts = [((dt.date(2024, 1, 1) + dt.timedelta(weeks=i)).isoformat(), 10 if i < 52 else 20) for i in range(104)]
    s = trends.seasonality(conn, "budget", fetch=lambda kw, geo: pts, today=dt.date(2026, 1, 1))
    assert s["trend_12m_pct"] == pytest.approx(100)


def test_sparse_data_flagged_with_broader_suggestion(conn):
    pts = [((dt.date(2024, 1, 1) + dt.timedelta(weeks=i)).isoformat(), 0 if i % 10 else 50) for i in range(104)]
    s = trends.seasonality(conn, "wedding planner spreadsheet", fetch=lambda kw, geo: pts, today=dt.date(2026, 1, 1))
    assert s["sparse"] is True
    assert s["broader"] == "wedding planner"
