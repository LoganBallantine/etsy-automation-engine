"""Run every test setup through REAL Microsoft Excel (Mac) and compare Excel's own answers with the Python model.
Excel here is unlicensed (view only: it cannot save), so values are read straight out of the open workbook via AppleScript.
Run: .venv/bin/python scripts/excel_check.py"""
import os
import subprocess
import sys
import datetime as dt
from pathlib import Path

sys.path.insert(0, os.getcwd())
sys.path.insert(0, os.path.join(os.getcwd(), "scripts"))
from factory import verify  # noqa: E402
from factory.brand import load_theme  # noqa: E402
from matrix_cases import P  # noqa: E402  (the product: --product <slug>, else the newest)
from matrix_cases import CASES  # noqa: E402

OUT = Path("out/excel-check").resolve()
HANDLER = '''
on fmtv(v)
  set c to class of v
  if c is text then return "s|" & v
  if c is date then return "d|" & (year of v as string) & "-" & (text -2 thru -1 of ("0" & ((month of v) as integer))) & "-" & (text -2 thru -1 of ("0" & (day of v)))
  if c is integer or c is real then return "n|" & (v as text)
  if c is boolean then return "b|" & (v as text)
  return "x|" & (c as text)
end fmtv
'''


def _as(v) -> str:
    """AppleScript literal for a value a buyer would type."""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (dt.datetime, dt.date)):
        d = v.date() if isinstance(v, dt.datetime) else v
        return str((d - dt.date(1899, 12, 30)).days)
    if isinstance(v, (int, float)):
        return repr(float(v))
    return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"'


def excel_read(path: Path, refs: list[str], sets: list[tuple[str, str, object]] = ()) -> tuple[dict, list[str]]:
    reads = "\n".join(f'    set out to out & "R|{r}|" & my fmtv(value of range "{r.split("!")[1].replace("$", "")}" of worksheet "{r.split("!")[0]}" of wb) & linefeed'
                      for r in refs)
    typed = "\n".join(f'  set value of range "{c}" of worksheet "{sh}" of wb to {_as(v)}' for sh, c, v in sets)
    script = HANDLER + f'''
tell application "Microsoft Excel"
  open POSIX file "{path}"
  delay 2
  set wb to active workbook
{typed}
  calculate
  delay 1
  set out to ""
{reads}
  repeat with i from 1 to (count of worksheets of wb)
    set ws to worksheet i of wb
    set n to 0
    try
      set r to special cells (used range of ws) type cell type formulas value errors
      set n to count of cells of r
    end try
    set out to out & "E|" & (name of ws) & "|" & n & linefeed
  end repeat
  close wb saving no
  return out
end tell'''
    res = subprocess.run(["osascript", "-"], input=script, capture_output=True, text=True, timeout=300)
    if res.returncode:
        raise RuntimeError(res.stderr.strip()[:400])
    vals, errs = {}, []
    for line in res.stdout.strip().splitlines():
        kind, *rest = line.split("|", 1)[0], *line.split("|")[1:]
        if kind == "R":
            ref, t, v = line.split("|", 3)[1:]
            vals[ref] = (float(v) if t == "n" else dt.date.fromisoformat(v) if t == "d" else v if t == "s" else f"<{t}:{v}>")
        elif kind == "E" and int(line.split("|")[2]):
            errs.append(f"{line.split('|')[1]}: {line.split('|')[2]} error cells")
    return vals, errs


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    theme, bad = load_theme("stone"), 0
    for name, f in list(CASES.items()) + [("BLANK template (no inputs)", None)]:
        path = OUT / "case.xlsx"
        P.build(path, theme, f)
        exp = P.expected(f) if f else {}
        vals, errs = excel_read(path, [ref for ref, _ in exp.values()])
        problems = list(errs)
        for k, (ref, want) in exp.items():
            if not verify._match(vals.get(ref), want):
                problems.append(f"{k} ({ref}): expected {verify._norm(want)!r}, Excel says {verify._norm(vals.get(ref))!r}")
        bad += bool(problems)
        print(f"{'PASS' if not problems else 'FAIL'}  {name:46} {problems[:3] if problems else 'real Excel agrees with the model'}")
    print("ALL PASS IN REAL EXCEL" if not bad else f"{bad} FAILED")
    return bad


if __name__ == "__main__":
    sys.exit(main())
