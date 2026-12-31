"""Verification gate: lints + LibreOffice headless recalculation + error scan + expected values."""
import datetime as dt
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, NamedTuple

import openpyxl

from factory import lint

ERRORS = ("#REF!", "#VALUE!", "#N/A", "#DIV/0!", "#NUM!", "#NAME?", "#NULL!")
SOFFICE = shutil.which("soffice") or "/opt/homebrew/bin/soffice"


RECALC_XCU = """<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<item oor:path="/org.openoffice.Office.Calc/Formula/Load"><prop oor:name="OOXMLRecalcMode" oor:op="fuse"><value>0</value></prop></item>
<item oor:path="/org.openoffice.Office.Calc/Formula/Load"><prop oor:name="ODFRecalcMode" oor:op="fuse"><value>0</value></prop></item>
</oor:items>
"""


class VerifyError(Exception):
    pass


@dataclass
class GateResult:
    ok: bool
    problems: list[str] = field(default_factory=list)


def recalc(xlsx: Path, outdir: Path) -> Path:
    """Open + recalculate in LibreOffice (own throwaway profile so a running LibreOffice never interferes)."""
    outdir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as prof:
        # LibreOffice never recalculates OOXML on load by default (it trusts cached values, which xlsxwriter
        # writes as 0). OOXMLRecalcMode=0 means "always recalculate".
        user = Path(prof) / "user"
        user.mkdir(parents=True)
        (user / "registrymodifications.xcu").write_text(RECALC_XCU)
        r = subprocess.run([SOFFICE, f"-env:UserInstallation=file://{prof}", "--headless", "--calc",
                            "--convert-to", "xlsx", "--outdir", str(outdir), str(xlsx)],
                           capture_output=True, text=True, timeout=120)
    out = outdir / Path(xlsx).name
    if r.returncode != 0 or not out.exists():
        raise VerifyError(f"LibreOffice recalc failed: {r.stderr[-300:]}")
    return out


def error_cells(xlsx: Path) -> list[str]:
    wb = openpyxl.load_workbook(xlsx, data_only=True)
    return [f"{ws.title}!{c.coordinate}={c.value}" for ws in wb for row in ws.iter_rows() for c in row
            if isinstance(c.value, str) and c.value.startswith(ERRORS)]


def values(xlsx: Path, cells: dict[str, str]) -> dict[str, Any]:
    wb = openpyxl.load_workbook(xlsx, data_only=True)
    out = {}
    for name, ref in cells.items():
        sheet, addr = ref.split("!")
        out[name] = wb[sheet.strip("'")][addr].value
    return out


def _norm(v):
    if isinstance(v, dt.datetime):
        return v.date().isoformat()
    if isinstance(v, dt.date):
        return v.isoformat()
    return v


def _match(got, want) -> bool:
    got, want = _norm(got), _norm(want)
    if isinstance(want, (int, float)) and isinstance(got, (int, float)):
        return abs(got - want) <= 0.005
    if want in ("", None):
        return got in ("", None)
    return got == want


def gate(book_path: Path, expected: dict[str, tuple[str, Any]], formulas: list[str], labels: list[str]) -> GateResult:
    problems = [f"formula not allowed: {v}" for v in lint.formula_violations(formulas)]
    problems += [f"British spelling: {v}" for v in lint.spelling_violations(" ".join(labels))]
    with tempfile.TemporaryDirectory() as tmp:
        try:
            out = recalc(Path(book_path), Path(tmp))
        except VerifyError as e:
            return GateResult(False, problems + [str(e)])
        problems += [f"error cell: {e}" for e in error_cells(out)]
        got = values(out, {k: ref for k, (ref, _) in expected.items()})
        for k, (ref, want) in expected.items():
            if not _match(got[k], want):
                problems.append(f"{k} ({ref}): expected {_norm(want)!r}, got {_norm(got[k])!r}")
    return GateResult(not problems, problems)


class Feature(NamedTuple):
    tab: str
    kind: str  # validation | cond_format | chart
    key: str   # range (validation, cond_format) or anchor cell (chart)


def xlsx_features(xlsx: Path) -> list[Feature]:
    """What the Excel build contains: the Sheets copy must keep every one of these (hidden tabs are skipped)."""
    from openpyxl.utils import get_column_letter
    out = []
    for ws in openpyxl.load_workbook(xlsx):
        if ws.sheet_state != "visible":
            continue
        out += [Feature(ws.title, "validation", str(d.sqref)) for d in ws.data_validations.dataValidation]
        out += [Feature(ws.title, "cond_format", str(cf.sqref)) for cf in ws.conditional_formatting]
        out += [Feature(ws.title, "chart", f"{get_column_letter(c.anchor._from.col + 1)}{c.anchor._from.row + 1}") for c in ws._charts]
    return out


def sheets_gate(snapshot, expected: dict[str, tuple[str, Any]], features: list[Feature]) -> GateResult:
    """Stage 2 gate over a Sheets read-back: no error cells, expected values, every Excel feature still present."""
    problems = [f"error cell: {e}" for e in snapshot.errors]
    for k, (ref, want) in expected.items():
        got = snapshot.values.get(ref)
        if isinstance(want, (dt.date, dt.datetime)) and isinstance(got, (int, float)):  # Sheets returns dates as serial numbers
            got = dt.date(1899, 12, 30) + dt.timedelta(days=got)
        if not _match(got, want):
            problems.append(f"{k} ({ref}): expected {_norm(want)!r}, got {_norm(got)!r}")
    have = set(snapshot.features)
    problems += [f"missing {f.kind} {f.tab}!{f.key}" for f in features if f not in have]
    return GateResult(not problems, problems)
