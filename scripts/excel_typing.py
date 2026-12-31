"""Simulate a buyer in REAL Microsoft Excel: open the BLANK workbook, enter every input (pick dropdown options, type dates and
amounts, tick Paid boxes), then read what Excel calculates and compare with the Python model. Also checks that every entered
value is allowed by that cell's dropdown rule. Excel here is unlicensed (view-only: it cannot save) but it accepts scripted
entries and recalculates. Run: .venv/bin/python scripts/excel_typing.py"""
import datetime as dt
import os
import sys

import openpyxl
from openpyxl.utils import range_boundaries

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.join(os.getcwd(), "scripts"))
import excel_check as X  # noqa: E402
from factory import verify  # noqa: E402
from factory.brand import load_theme  # noqa: E402
from matrix_cases import P  # noqa: E402  (the product: --product <slug>, else the newest)
from matrix_cases import CASES  # noqa: E402


def inputs_of(blank_path, filled_path):
    """Cells a buyer types: constants in the filled workbook that differ from the blank one (formulas are never typed)."""
    b, f = openpyxl.load_workbook(blank_path), openpyxl.load_workbook(filled_path)
    out = []
    for ws in f:
        if ws.sheet_state != "visible":
            continue
        for row in ws.iter_rows():
            for c in row:
                v = c.value
                if v is None or (isinstance(v, str) and v.startswith("=")) or v == b[ws.title][c.coordinate].value:
                    continue
                out.append((ws.title, c.coordinate, v))
    return out, f


def allowed(wb, sheet, coord, value):
    """If the cell has a list dropdown, is the value one of its options? (None = no list rule on this cell)"""
    from openpyxl.utils.cell import coordinate_from_string, column_index_from_string
    col, row = coordinate_from_string(coord)
    ci = column_index_from_string(col)
    for dv in wb[sheet].data_validations.dataValidation:
        if dv.type != "list":
            continue
        for rng in str(dv.sqref).split():
            c0, r0, c1, r1 = range_boundaries(rng)
            if c0 <= ci <= c1 and r0 <= row <= r1:
                src = dv.formula1.strip('"') if not dv.formula1.lstrip("=").startswith(("_calc", "$", "Setup")) else None
                if src is not None:
                    return value in src.split(",")
                ref = dv.formula1.lstrip("=")
                tab, cells = ref.split("!")
                (a, b) = cells.replace("$", "").split(":")
                opts = [r[0].value for r in wb[tab][a:b]]
                return value in opts
    return None


def main() -> int:
    theme, bad = load_theme("stone"), 0
    blank = X.OUT / "typed-blank.xlsx"
    P.build(blank, theme, None)
    for name, f in CASES.items():
        filled = X.OUT / "typed-filled.xlsx"
        P.build(filled, theme, f)
        sets, wb = inputs_of(blank, filled)
        exp = P.expected(f)
        problems = []
        for sh, c, v in sets:
            if allowed(wb, sh, c, v) is False:
                problems.append(f"{sh}!{c}={v!r} is not an option in that cell's dropdown")
        vals, errs = X.excel_read(blank, [ref for ref, _ in exp.values()], sets)
        problems += errs
        for k, (ref, want) in exp.items():
            if not verify._match(vals.get(ref), want):
                problems.append(f"{k} ({ref}): expected {verify._norm(want)!r}, Excel says {verify._norm(vals.get(ref))!r}")
        bad += bool(problems)
        print(f"{'PASS' if not problems else 'FAIL'}  {name:46} typed {len(sets):3} inputs  {problems[:3] if problems else ''}")
    print("ALL PASS: a buyer typing these into real Excel gets the right answers" if not bad else f"{bad} FAILED")
    return bad


if __name__ == "__main__":
    sys.exit(main())
