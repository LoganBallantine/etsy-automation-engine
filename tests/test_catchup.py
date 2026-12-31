import datetime as dt
import time

import pytest

from etsy import auth
from intel import catchup
from intel.db import connect

NOW = dt.datetime(2026, 11, 23, 9, 0)


@pytest.fixture
def conn(tmp_path):
    return connect(tmp_path / "t.db")


def run_row(conn, hours_ago, status="ok", job="snapshot"):
    ts = int((NOW - dt.timedelta(hours=hours_ago)).timestamp())
    conn.execute("insert into runs(job, started_ts, finished_ts, status) values (?,?,?,?)", (job, ts, ts, status))


def test_due_after_20h(conn):
    run_row(conn, 21)
    assert catchup.due(conn, NOW)


def test_not_due_when_recent_ok(conn):
    run_row(conn, 5)
    assert not catchup.due(conn, NOW)


def test_failed_run_does_not_count_as_recent(conn):
    run_row(conn, 21)
    run_row(conn, 1, status="failed")
    assert catchup.due(conn, NOW)


def test_due_when_never_run(conn):
    assert catchup.due(conn, NOW)


def test_daily_alerts_on_auth_expired(conn, monkeypatch):
    alerts = []

    def expired(_):
        raise auth.AuthExpired("x")

    monkeypatch.setattr(auth, "access_token", expired)
    rc = catchup.run_daily(conn, api=None, keystring="K", shops=["S"], today=NOW.date(),
                           alert=lambda s, b: alerts.append((s, b)))
    assert rc == 1
    assert "python -m intel auth" in alerts[0][1]


def test_daily_runs_keywords_only_on_sunday(conn, monkeypatch):
    calls = []
    monkeypatch.setattr(auth, "access_token", lambda k: "A")
    monkeypatch.setattr(catchup.snapshot, "run", lambda *a, **k: calls.append("snap") or catchup.snapshot.RunResult(1))
    monkeypatch.setattr(catchup, "_weekly_keywords", lambda *a: calls.append("kw"))
    sunday, monday = dt.date(2026, 11, 22), dt.date(2026, 11, 23)
    run_row(conn, 24, job="keywords")
    catchup.run_daily(conn, None, "K", ["S"], monday, alert=lambda s, b: None, now=NOW)
    catchup.run_daily(conn, None, "K", ["S"], sunday, alert=lambda s, b: None, now=NOW)
    assert calls == ["snap", "snap", "kw"]


def test_daily_alerts_on_snapshot_failure(conn, monkeypatch):
    alerts = []
    monkeypatch.setattr(auth, "access_token", lambda k: "A")

    def boom(*a, **k):
        raise RuntimeError("429 storm")

    monkeypatch.setattr(catchup.snapshot, "run", boom)
    assert catchup.run_daily(conn, None, "K", ["S"], NOW.date(), alert=lambda s, b: alerts.append(b)) == 1
    assert "429 storm" in alerts[0]


def test_missed_sunday_keywords_caught_up(conn, monkeypatch):
    calls = []
    monkeypatch.setattr(auth, "access_token", lambda k: "A")
    monkeypatch.setattr(catchup.snapshot, "run", lambda *a, **k: catchup.snapshot.RunResult(1))
    monkeypatch.setattr(catchup, "_weekly_keywords", lambda *a: calls.append("kw"))
    run_row(conn, 24 * 8, job="keywords")
    catchup.run_daily(conn, None, "K", ["S"], dt.date(2026, 11, 24), alert=lambda s, b: None, now=NOW)
    assert calls == ["kw"]
