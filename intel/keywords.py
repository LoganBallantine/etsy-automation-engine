"""Keyword market scan, demand/opportunity heuristics (est), and keyword discovery from tags."""
import datetime as dt
import json
import math
import statistics
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from etsy.client import Etsy
from intel.config import ROOT

KEYWORDS_FILE = ROOT / "keywords.txt"  # baseline, in git
DISCOVERED_FILE = ROOT / "keywords.discovered.txt"  # auto-discovered, gitignored, capped
MAX_DISCOVERED = 60


@dataclass
class KwSummary:
    keyword: str
    total_results: int
    median_price_usd: float
    median_favs: float
    median_age_days: float
    demand_est: float
    opportunity_est: float
    top_tags: list[tuple[str, int]]


def load(path: Path = KEYWORDS_FILE) -> list[str]:
    if not path.exists():
        return []
    return [l.strip() for l in path.read_text().splitlines() if l.strip() and not l.startswith("#")]


def active(path: Path = KEYWORDS_FILE, discovered_path: Path | None = None) -> list[str]:
    discovered_path = discovered_path or DISCOVERED_FILE
    base = load(path)
    seen = {k.lower() for k in base}
    return base + [k for k in load(discovered_path) if k.lower() not in seen]


def scan(conn, api: Etsy, keyword: str, snap_date: str) -> None:
    page = api.get("/listings/active", keywords=keyword, sort_on="score", limit=100)
    conn.execute("DELETE FROM keyword_results WHERE keyword=? AND snap_date=?", (keyword, snap_date))
    for rank, l in enumerate(page.get("results", []), 1):
        p = l["price"]
        conn.execute("INSERT OR IGNORE INTO listings VALUES (?,?,?,?,?,?)",
                     (l["listing_id"], l.get("shop_id"), l.get("title"), l.get("original_creation_timestamp"),
                      l.get("url"), None))
        conn.execute("INSERT INTO keyword_results VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                     (keyword, snap_date, rank, l["listing_id"], l.get("shop_id"), p["amount"] / p["divisor"],
                      p["currency_code"], l.get("num_favorers"), l.get("views"),
                      l.get("original_creation_timestamp"), json.dumps(l.get("tags") or []), page.get("count", 0)))
    conn.commit()


def scan_all(conn, api: Etsy, snap_date: str, path: Path = KEYWORDS_FILE,
             discovered_path: Path | None = None) -> list[str]:
    """Scan every active keyword, then discover new ones for next time. Returns newly discovered keywords."""
    for kw in active(path, discovered_path):
        scan(conn, api, kw, snap_date)
    return discover(conn, path=path, discovered_path=discovered_path)


def _latest(conn, keyword):
    d = conn.execute("SELECT max(snap_date) FROM keyword_results WHERE keyword=?", (keyword,)).fetchone()[0]
    rows = conn.execute("SELECT * FROM keyword_results WHERE keyword=? AND snap_date=? ORDER BY rank",
                        (keyword, d)).fetchall()
    return d, rows


def summary(conn, keyword: str) -> KwSummary:
    d, rows = _latest(conn, keyword)
    if not rows:
        raise LookupError(f"keyword not scanned yet: {keyword}")
    fx = conn.execute("SELECT rates_json FROM fx WHERE snap_date<=? ORDER BY snap_date DESC LIMIT 1", (d,)).fetchone()
    rates = json.loads(fx[0]) if fx else {"USD": 1.0}
    day = dt.date.fromisoformat(d)

    def age(r):
        return max((day - dt.date.fromtimestamp(r["created_ts"] or 0)).days, 1)

    # Unknown currency (no rate) is excluded, never treated as USD.
    usd = [r["price_amount"] if r["currency"] == "USD" else r["price_amount"] / rates[r["currency"]]
           for r in rows if r["currency"] == "USD" or rates.get(r["currency"])]
    demand = sum((r["num_favorers"] or 0) / age(r) for r in rows if r["rank"] <= 48)
    total = rows[0]["total_results"] if rows else 0
    tags = Counter(t for r in rows for t in set(json.loads(r["tags"])))
    med = lambda xs: statistics.median(xs) if xs else 0
    return KwSummary(keyword, total, med(usd), med([r["num_favorers"] or 0 for r in rows]),
                     med([age(r) for r in rows]), demand, demand / math.log10(total + 10), tags.most_common(30))


def discover(conn, min_count: int = 3, path: Path = KEYWORDS_FILE, max_new: int = 20,
             discovered_path: Path | None = None, max_total: int = MAX_DISCOVERED) -> list[str]:
    """Add frequent multi-word tags as new keywords (separate file), then keep only the best `max_total`
    discovered keywords by opportunity_est (never-scanned ones are kept until scanned)."""
    discovered_path = discovered_path or DISCOVERED_FILE
    current = active(path, discovered_path)
    known = {k.lower() for k in current}
    counts: Counter = Counter()
    for kw in current:
        _, rows = _latest(conn, kw)
        for r in rows:
            counts.update({t.lower() for t in json.loads(r["tags"]) if " " in t.strip()})
    ranked = sorted(((t, c) for t, c in counts.items() if c >= min_count and t not in known), key=lambda x: (-x[1], x[0]))
    new = [t for t, _ in ranked[:max_new]]
    disc = load(discovered_path) + new

    def opp(kw):
        try:
            return summary(conn, kw).opportunity_est
        except LookupError:
            return float("inf")

    if len(disc) > max_total:
        keep = set(sorted(disc, key=opp, reverse=True)[:max_total])
        disc = [k for k in disc if k in keep]
    if new or len(disc) != len(load(discovered_path)):
        discovered_path.write_text(f"# auto-discovered (updated {dt.date.today().isoformat()}); capped at {max_total}\n"
                                   + "\n".join(disc) + "\n")
    return [k for k in new if k in disc]
