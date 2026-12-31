import json

from factory import reprice

L = lambda **k: {"listing_id": 1, "slug": "a", "old_nzd": 23.05, "usd_target": 7.50, **k}


def test_reprice_holds_usd_target_in_nzd():
    p = reprice.plan([L(old_nzd=20.00)], 0.5422)
    assert p == [{"listing_id": 1, "slug": "a", "old": 20.0, "new": 23.05, "change_pct": 15.25}]


def test_reprice_skips_tiny_changes():
    assert reprice.plan([L(old_nzd=23.00)], 0.5422) == []  # 0.2% change


def test_reprice_dry_run_writes_nothing(monkeypatch, tmp_path):
    class C:
        def __init__(s): s.calls = []
        def get(s, *a, **k): s.calls.append("get"); return {}
        def put(s, *a, **k): s.calls.append("put")
    c = C(); out = reprice.run(c, 1, [L(old_nzd=20.0)], 0.5422, apply=False, log=tmp_path / "l.log")
    assert c.calls == [] and out[0]["new"] == 23.05


def test_bad_fx_changes_nothing(tmp_path):
    out = reprice.run(object(), 1, [L(old_nzd=20.0)], None, apply=True, log=tmp_path / "l.log")
    assert out == [] and "fx" in (tmp_path / "l.log").read_text().lower()


def test_apply_calls_set_price_and_logs_usd_with_nzd(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(reprice.publish, "set_price", lambda cl, lid, price: seen.append((lid, price)))
    reprice.run(object(), 1, [L(old_nzd=20.0)], 0.5422, apply=True, log=tmp_path / "l.log")
    assert seen == [(1, 23.05)] and "US$7.50 (NZ$13.83)" in (tmp_path / "l.log").read_text()
