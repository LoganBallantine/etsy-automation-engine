import datetime as dt
import json

import pytest
import responses

from etsy.client import BASE, Etsy
from intel import keywords as K
from intel.db import connect

SNAP = "2026-11-22"
NOW = int(dt.datetime(2026, 11, 22).timestamp())


def item(lid, favs, age_days, tags=(), price=1500, cur="USD"):
    return {"listing_id": lid, "shop_id": 9, "num_favorers": favs, "views": 0, "tags": list(tags),
            "original_creation_timestamp": NOW - age_days * 86400,
            "price": {"amount": price, "divisor": 100, "currency_code": cur}}


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path / "t.db")
    c.execute("insert into fx values (?,?)", (SNAP, json.dumps({"USD": 1.0, "NZD": 2.0})))
    return c


@pytest.fixture
def api(fake_keyring):
    fake_keyring[("etsy-automation", "etsy_shared_secret")] = "SEC"
    return Etsy("KEY", min_interval=0)


def scan_with(conn, api, kw, results, total=None):
    responses.get(BASE + "/listings/active", json={"count": total or len(results), "results": results})
    K.scan(conn, api, kw, SNAP)


@responses.activate
def test_demand_est_formula(conn, api):
    scan_with(conn, api, "budget", [item(1, 100, 10), item(2, 50, 50), item(3, 0, 1)])
    assert K.summary(conn, "budget").demand_est == pytest.approx(100 / 10 + 50 / 50 + 0)


@responses.activate
def test_top_tags_counted_across_results(conn, api):
    scan_with(conn, api, "budget", [item(1, 1, 1, ["budget planner", "excel"]), item(2, 1, 1, ["budget planner"])])
    assert K.summary(conn, "budget").top_tags[0] == ("budget planner", 2)


@responses.activate
def test_price_normalised_to_usd(conn, api):
    scan_with(conn, api, "budget", [item(1, 1, 1, price=3000, cur="NZD")])
    assert K.summary(conn, "budget").median_price_usd == pytest.approx(15)


@responses.activate
def test_opportunity_higher_for_fewer_results(conn, api):
    scan_with(conn, api, "a", [item(1, 100, 10)], total=50)
    scan_with(conn, api, "b", [item(2, 100, 10)], total=5000)
    assert K.summary(conn, "a").opportunity_est > K.summary(conn, "b").opportunity_est


@responses.activate
def test_discover_adds_new_multiword_tags_only(conn, api, tmp_path):
    f = tmp_path / "keywords.txt"
    f.write_text("budget spreadsheet\n")
    tags = ["budget spreadsheet", "sinking funds tracker", "excel"]
    scan_with(conn, api, "budget spreadsheet", [item(i, 1, 1, tags) for i in range(1, 4)])
    d = tmp_path / "disc.txt"
    added = K.discover(conn, min_count=3, path=f, discovered_path=d)
    assert added == ["sinking funds tracker"]
    assert "sinking funds tracker" in d.read_text()
    assert K.discover(conn, min_count=3, path=f, discovered_path=d) == []


def test_load_keywords_skips_comments(tmp_path):
    f = tmp_path / "k.txt"
    f.write_text("# hdr\nbudget spreadsheet\n\n# discovered 2026-11-22\nfoo bar\n")
    assert K.load(f) == ["budget spreadsheet", "foo bar"]


@responses.activate
def test_discover_capped_most_frequent_first(conn, api, tmp_path):
    f = tmp_path / "keywords.txt"
    f.write_text("budget spreadsheet\n")
    results = [item(i, 1, 1, ["common tag", "rare tag"] if i <= 3 else ["common tag"]) for i in range(1, 6)]
    scan_with(conn, api, "budget spreadsheet", results)
    assert K.discover(conn, min_count=3, path=f, max_new=1, discovered_path=tmp_path / "d.txt") == ["common tag"]


def test_cli_ranks_by_opportunity_without_scan(conn, tmp_path, monkeypatch, capsys):
    from intel import config
    from intel.__main__ import main
    f = tmp_path / "k.txt"
    f.write_text("a\nb\nnever scanned\n")
    for kw, total in (("a", 50), ("b", 5000)):
        conn.execute("insert into keyword_results values (?,?,1,1,9,15,'USD',100,0,?,'[]',?)", (kw, SNAP, NOW - 864000, total))
    conn.commit()
    db = conn.execute("pragma database_list").fetchone()[2]
    monkeypatch.setattr(config, "load", lambda: config.Config("K", [], "", db))
    main(["keywords", "--file", str(f), "--no-scan", "--json"])
    rows = json.loads(capsys.readouterr().out)
    assert [r["keyword"] for r in rows] == ["a", "b"]
