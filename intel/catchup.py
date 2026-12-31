"""Daily job (snapshot + Sunday keyword/gap scan) and wake/login catch-up."""
import datetime as dt
import traceback

from etsy import auth
from intel import gaps, keywords, snapshot

DUE_HOURS = 20


def due(conn, now: dt.datetime) -> bool:
    r = conn.execute("SELECT max(finished_ts) FROM runs WHERE job='snapshot' AND status='ok'").fetchone()[0]
    return r is None or (now - dt.datetime.fromtimestamp(r)) > dt.timedelta(hours=DUE_HOURS)


def _weekly_keywords(conn, api, snap_date: str) -> None:
    run_id = snapshot.start_run(conn, "keywords")
    try:
        new = keywords.scan_all(conn, api, snap_date)
        for kw in keywords.active():
            gaps.fetch_keyword_reviews(conn, api, kw, snap_date)
    except Exception as e:
        snapshot.finish_run(conn, run_id, "failed", repr(e)[:500])
        raise
    snapshot.finish_run(conn, run_id, "ok", f"discovered: {', '.join(new)}" if new else None)


def keywords_due(conn, now: dt.datetime) -> bool:
    r = conn.execute("SELECT max(finished_ts) FROM runs WHERE job='keywords' AND status='ok'").fetchone()[0]
    return r is None or (now - dt.datetime.fromtimestamp(r)) > dt.timedelta(days=7)


def run_daily(conn, api, keystring: str, shops: list[str], today: dt.date, alert, now: dt.datetime | None = None) -> int:
    """Competitor snapshot runs even if Etsy login expired (it only needs the API key)."""
    now, rc = now or dt.datetime.now(), 0
    try:
        auth.access_token(keystring)  # exercises the rotating refresh token daily (90-day expiry)
    except auth.AuthExpired as e:
        alert("Etsy intel: login expired", f"Etsy login expired: run `python -m intel auth` in ~/Desktop/Etsy.\n\n{e}")
        rc = 1
    try:
        res = snapshot.run(conn, api, shops, today.isoformat())
        if res.failed:
            alert("Etsy intel: some shops failed", "Snapshot skipped these shops (renamed/closed? check TRACKED_SHOPS):\n"
                  + "\n".join(f"- {k}: {v}" for k, v in res.failed.items()))
            rc = 1
        if today.weekday() == 6 or keywords_due(conn, now):
            _weekly_keywords(conn, api, today.isoformat())
    except Exception as e:
        alert("Etsy intel: daily run failed", f"{e!r}\n\n{traceback.format_exc()[-1500:]}")
        return 1
    return rc
