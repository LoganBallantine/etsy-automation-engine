"""Google-side demand: autocomplete phrases (free, unofficial endpoint) + Keyword Planner CSV import (volumes)."""
import csv
import datetime as dt
import io
import json
import re
from pathlib import Path

import requests

SUGGEST_URL = "https://suggestqueries.google.com/complete/search"
MODIFIERS = ["template", "free", "excel", "google sheets", "for", "printable", "best", "how to"]
CACHE_DAYS = 7


def suggest(conn, keyword: str, gl: str = "us", today: dt.date | None = None) -> list[str]:
    """What people type into Google around a keyword. Cached 7 days; failures return []."""
    today = today or dt.date.today()
    row = conn.execute("SELECT fetched_date, json FROM google_suggest WHERE keyword=? AND gl=?", (keyword, gl)).fetchone()
    if row and (today - dt.date.fromisoformat(row[0])).days < CACHE_DAYS:
        return json.loads(row[1])
    out: list[str] = []
    try:
        for q in [keyword] + [f"{keyword} {m}" for m in MODIFIERS]:
            r = requests.get(SUGGEST_URL, params={"client": "firefox", "q": q, "hl": "en", "gl": gl}, timeout=15)
            r.raise_for_status()
            for s in json.loads(r.text)[1]:
                if s not in out:
                    out.append(s)
    except Exception:
        return []
    conn.execute("INSERT OR REPLACE INTO google_suggest VALUES (?,?,?,?)", (keyword, gl, today.isoformat(), json.dumps(out)))
    conn.commit()
    return out


def _num(s: str) -> float:
    s = s.strip().upper().replace(",", "")
    mult = 1000 if s.endswith("K") else 1_000_000 if s.endswith("M") else 1
    return float(s.rstrip("KM")) * mult


def range_mid(s: str) -> int | None:
    """'1K – 10K' -> 5500; '22200' -> 22200 (Keyword Planner shows ranges until the account spends)."""
    parts = [p for p in re.split(r"\s*[–-]\s*", (s or "").strip()) if p]
    try:
        nums = [_num(p) for p in parts]
    except ValueError:
        return None
    return round(sum(nums) / len(nums)) if nums else None


def _float(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def import_keyword_planner(conn, path: Path, today: dt.date | None = None) -> int:
    """Import a Google Ads Keyword Planner export (UTF-16 tab-separated, 2 preamble lines; UTF-8 CSV also OK)."""
    raw = Path(path).read_bytes()
    text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig")
    lines = text.splitlines()
    start = next(i for i, l in enumerate(lines) if l.split("\t")[0].split(",")[0].strip().strip('"') == "Keyword")
    delim = "\t" if "\t" in lines[start] else ","
    n = 0
    for r in csv.DictReader(io.StringIO("\n".join(lines[start:])), delimiter=delim):
        kw = (r.get("Keyword") or "").strip().lower()
        if not kw:
            continue
        avg = (r.get("Avg. monthly searches") or "").strip()
        conn.execute("INSERT OR REPLACE INTO google_volume VALUES (?,?,?,?,?,?,?,?,?)",
                     (kw, avg, range_mid(avg), r.get("Competition"), r.get("YoY change"),
                      _float(r.get("Top of page bid (low range)")), _float(r.get("Top of page bid (high range)")),
                      (today or dt.date.today()).isoformat(), Path(path).name))
        n += 1
    conn.commit()
    return n
