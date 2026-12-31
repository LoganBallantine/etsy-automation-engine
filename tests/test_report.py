import json

import pytest

from intel import config, report
from intel.__main__ import main
from intel.db import connect
from tests.test_estimate import snap


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "t.db"
    c = connect(path)
    c.execute("insert into shops values (1,'S','u',0)")
    snap(c, 0, 100, 10, {1: (10, 1, 2, 5), 2: (10, 1, 2, 30), 3: (10, 1, 2, 15)})
    snap(c, 1, 103, 10, {1: (20, 1, 2, 5), 2: (20, 1, 2, 30), 3: (20, 1, 2, 15)})
    monkeypatch.setattr(config, "load", lambda: config.Config("K", ["S"], "", path))
    return c


def test_top_sorted_by_revenue_desc(db):
    rows = report.top(db, "S", by="revenue", n=10)
    assert [r["title"] for r in rows] == ["L2", "L3", "L1"]


def test_estimated_columns_labelled_est(db):
    est_keys = {"sales_est_month", "revenue_est_usd_month", "revenue_est_nzd_month"}
    assert est_keys <= set(report.top(db, "S", by="sales", n=10)[0])
    assert all("est" in k for k in report.shop_report(db, "S") if k.startswith(("revenue", "monthly")))


def test_shop_report_exact_sales(db):
    r = report.shop_report(db, "S")
    assert r["lifetime_sales"] == 103 and r["sales_last_7d"] == 3


def test_json_output_parses(db, capsys):
    main(["top", "S", "--by", "revenue", "--json"])
    assert json.loads(capsys.readouterr().out)[0]["title"] == "L2"


def test_unknown_shop_message(db):
    with pytest.raises(SystemExit, match="not tracked"):
        report.shop_report(db, "Nope")
