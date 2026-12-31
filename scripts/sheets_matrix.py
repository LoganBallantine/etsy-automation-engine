"""Live check: build the paycheck workbook for many setups, run each through LibreOffice (Excel stand-in) AND Google Sheets,
compare the Dashboard/Setup numbers with the independent Python model. Run: .venv/bin/python scripts/sheets_matrix.py"""
import datetime as dt
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.join(os.getcwd(), "scripts"))
from factory import gauth, gsheet, release, verify  # noqa: E402
from factory.brand import load_theme  # noqa: E402
from matrix_cases import P  # noqa: E402  (the product: --product <slug>, else the newest)

from matrix_cases import CASES  # noqa: E402
theme = load_theme("stone")
drive, sheets = gauth.services()
bad = 0
with tempfile.TemporaryDirectory() as t:
    cases = list(CASES.items()) + [("BLANK template (no inputs)", None)]
    for name, f in cases:
        path = Path(t) / "c.xlsx"
        book = P.build(path, theme, f)
        exp = P.expected(f) if f else {}
        lo = verify.gate(path, exp, book.formulas, book.labels)
        sid = gsheet.upload(drive, path, f"matrix {name}")
        try:
            g = release._gate_sheet(sheets, sid, path, exp)
        finally:
            drive.files().delete(fileId=sid).execute()
        ok = lo.ok and g.ok
        bad += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name:46} LibreOffice={'ok' if lo.ok else lo.problems[:2]}  GoogleSheets={'ok' if g.ok else g.problems[:3]}")
print("ALL PASS" if not bad else f"{bad} FAILED")
