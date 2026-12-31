import datetime as dt

import pytest
import responses

from intel import google
from intel.db import connect


@pytest.fixture
def conn(tmp_path):
    return connect(tmp_path / "t.db")


@responses.activate
def test_suggest_expands_modifiers_dedupes_and_caches(conn):
    def cb(req):
        from urllib.parse import parse_qs, urlparse
        q = parse_qs(urlparse(req.url).query)["q"][0]
        return 200, {}, f'["{q}", ["{q} template", "paycheck budget spreadsheet free", "{q} template"]]'
    responses.add_callback(responses.GET, google.SUGGEST_URL, callback=cb)
    got = google.suggest(conn, "paycheck budget spreadsheet", today=dt.date(2026, 11, 23))
    assert "paycheck budget spreadsheet free" in got and got.count("paycheck budget spreadsheet template") == 1
    n = len(responses.calls)
    assert n == len(google.MODIFIERS) + 1
    google.suggest(conn, "paycheck budget spreadsheet", today=dt.date(2026, 11, 25))
    assert len(responses.calls) == n  # cached


@responses.activate
def test_suggest_failure_returns_empty(conn):
    responses.get(google.SUGGEST_URL, status=429)
    assert google.suggest(conn, "x", today=dt.date(2026, 11, 23)) == []


KP_CSV = ("Keyword Stats 2026-11-23 at 10_00_00\nAll locations\n"
          "Keyword\tCurrency\tAvg. monthly searches\tThree month change\tYoY change\tCompetition\tCompetition (indexed value)\t"
          "Top of page bid (low range)\tTop of page bid (high range)\n"
          "paycheck budget spreadsheet\tUSD\t1K – 10K\t0%\t+900%\tLow\t12\t0.45\t1.80\n"
          "budget spreadsheet\tUSD\t22200\t-18%\t0%\tLow\t20\t0.80\t2.95\n")


def test_import_keyword_planner_utf16_tsv(conn, tmp_path):
    f = tmp_path / "kp.csv"
    f.write_bytes(KP_CSV.encode("utf-16"))
    n = google.import_keyword_planner(conn, f, today=dt.date(2026, 11, 23))
    assert n == 2
    rows = {r["keyword"]: r for r in conn.execute("select * from google_volume")}
    assert rows["budget spreadsheet"]["avg_monthly_mid"] == 22200
    assert rows["paycheck budget spreadsheet"]["avg_monthly"] == "1K – 10K"
    assert rows["paycheck budget spreadsheet"]["avg_monthly_mid"] == 5500
    assert rows["paycheck budget spreadsheet"]["competition"] == "Low"


def test_range_midpoint():
    assert google.range_mid("100 – 1K") == 550
    assert google.range_mid("10K – 100K") == 55000
    assert google.range_mid("880") == 880
    assert google.range_mid("") is None
