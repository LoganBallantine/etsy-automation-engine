"""Seasonality + 12-month trend from Google Trends (unofficial API). Degrades to None; never breaks other commands."""
import datetime as dt
import json
import statistics

CACHE_DAYS = 7


def _pytrends_fetch(keyword: str, geo: str) -> list[tuple[str, float]]:
    from pytrends.request import TrendReq  # optional dep; imported lazily
    t = TrendReq(hl="en-US", tz=0, timeout=(10, 30))
    t.build_payload([keyword], timeframe="today 5-y", geo=geo)
    df = t.interest_over_time()
    if df.empty:
        return []
    df = df.iloc[:-1]  # last week is partial
    return [(idx.date().isoformat(), float(v)) for idx, v in df[keyword].items()]


def seasonality(conn, keyword: str, geo: str = "US", fetch=_pytrends_fetch, today: dt.date | None = None) -> dict | None:
    today = today or dt.date.today()
    row = conn.execute("SELECT fetched_date, json FROM trends_cache WHERE keyword=? AND geo=?", (keyword, geo)).fetchone()
    if row and (today - dt.date.fromisoformat(row[0])).days < CACHE_DAYS:
        pts = json.loads(row[1])
    else:
        try:
            pts = fetch(keyword, geo)
        except Exception:
            return None
        conn.execute("INSERT OR REPLACE INTO trends_cache VALUES (?,?,?,?)", (keyword, geo, today.isoformat(), json.dumps(pts)))
        conn.commit()
    if not pts:
        return None
    by_month: dict[int, list[float]] = {}
    for d, v in pts:
        by_month.setdefault(dt.date.fromisoformat(d).month, []).append(v)
    avg = {m: statistics.mean(vs) for m, vs in sorted(by_month.items())}
    last, prev = [v for _, v in pts[-52:]], [v for _, v in pts[-104:-52]]
    trend = (statistics.mean(last) / statistics.mean(prev) - 1) * 100 if prev and statistics.mean(prev) else None
    sparse = sum(1 for _, v in pts if v == 0) > len(pts) / 2  # too little Google volume for a real pattern
    words = keyword.split()
    return {"keyword": keyword, "geo": geo, "sparse": sparse,
            "broader": " ".join(words[:-1]) if sparse and len(words) > 1 else None, "by_month": avg,
            "peak_months": sorted(avg, key=avg.get, reverse=True)[:3],
            "trend_12m_pct": None if trend is None else round(trend, 1)}
