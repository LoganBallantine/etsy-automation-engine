import pytest

from factory import blocks, verify
from factory.brand import load_theme


def make(tmp_path, f, name="t.xlsx"):
    p = tmp_path / name
    with blocks.Book(p, load_theme("stone")) as b:
        ws = b.sheet("S")
        blocks.formula(b, ws, "B2", f)
    return p, b


def test_recalc_computes_formula(tmp_path):
    p, _ = make(tmp_path, "=1+1")
    out = verify.recalc(p, tmp_path / "re")
    assert verify.values(out, {"x": "S!B2"})["x"] == 2


def test_error_cells_found(tmp_path):
    p, _ = make(tmp_path, "=1/0")
    out = verify.recalc(p, tmp_path / "re")
    assert verify.error_cells(out) == ["S!B2=#DIV/0!"]


def test_gate_fails_on_lint(tmp_path):
    p, b = make(tmp_path, "=XLOOKUP(1,A:A,B:B)")
    r = verify.gate(p, {}, b.formulas, ["Pick a colour"])
    assert not r.ok and any("XLOOKUP" in x for x in r.problems) and any("colour" in x for x in r.problems)


def test_gate_ok(tmp_path):
    p, b = make(tmp_path, "=ROUND(10/3,2)")
    r = verify.gate(p, {"third": ("S!B2", 3.33)}, b.formulas, b.labels)
    assert r.ok, r.problems


def test_gate_value_mismatch(tmp_path):
    p, b = make(tmp_path, "=2+2")
    r = verify.gate(p, {"four": ("S!B2", 5)}, b.formulas, b.labels)
    assert not r.ok and "four" in r.problems[0]
