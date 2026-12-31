"""Mine competitor reviews for what buyers say is missing / wished for."""
import datetime as dt
import re
from dataclasses import dataclass

from etsy.client import Etsy

GAP_PATTERNS = re.compile(
    r"wish|would be (nice|great|better)|missing|doesn'?t have|does not have|can'?t|cannot|no way to|hard to|"
    r"confusing|didn'?t work|not work|only works in|instead of|should (have|include)|\blacks?\b|need(ed)? (a|an|to)|"
    r"excel|google sheets|mobile|ipad|currency|biweekly|weekly", re.I)
REFETCH_DAYS = 28
TOP_PER_KEYWORD = 20


@dataclass
class Snippet:
    listing_id: int
    title: str
    rating: int
    sentence: str


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text or "") if s.strip()]


def snippets(conn, *, shop_id=None, keyword=None, limit=200) -> list[Snippet]:
    if keyword:
        rows = conn.execute(
            "SELECT r.*, l.title FROM reviews r LEFT JOIN listings l USING(listing_id) WHERE r.listing_id IN "
            "(SELECT listing_id FROM keyword_results WHERE keyword=? AND snap_date="
            "(SELECT max(snap_date) FROM keyword_results WHERE keyword=?)) ORDER BY r.rating, r.created_ts DESC",
            (keyword, keyword)).fetchall()
    else:
        rows = conn.execute("SELECT r.*, l.title FROM reviews r LEFT JOIN listings l USING(listing_id) "
                            "WHERE r.shop_id=? ORDER BY r.rating, r.created_ts DESC", (shop_id,)).fetchall()
    out = []
    for r in rows:
        for s in _sentences(r["review"]):
            if (r["rating"] or 5) <= 4 or GAP_PATTERNS.search(s):
                out.append(Snippet(r["listing_id"], r["title"] or "", r["rating"], s))
                if len(out) >= limit:
                    return out
    return out


def gap_text(r: dict) -> str | None:
    text = r.get("review") or ""
    return text if text and ((r.get("rating") or 5) <= 4 or GAP_PATTERNS.search(text)) else None


def fetch_keyword_reviews(conn, api: Etsy, keyword: str, snap_date: str, top: int = TOP_PER_KEYWORD) -> None:
    """Pull reviews for a keyword's top listings; skip listings fetched within REFETCH_DAYS (API budget)."""
    cutoff = (dt.date.fromisoformat(snap_date) - dt.timedelta(days=REFETCH_DAYS)).isoformat()
    ids = [r[0] for r in conn.execute(
        "SELECT listing_id FROM keyword_results WHERE keyword=? AND snap_date=? AND rank<=? AND listing_id NOT IN "
        "(SELECT listing_id FROM review_fetches WHERE fetched_date>?)", (keyword, snap_date, top, cutoff))]
    for lid in ids:
        for r in api.get(f"/listings/{lid}/reviews", limit=100).get("results", []):
            conn.execute("INSERT OR REPLACE INTO reviews VALUES (?,?,?,?,?,?)",
                         (r.get("shop_id"), lid, r.get("rating"), gap_text(r), r.get("language"),
                          r.get("create_timestamp") or r.get("created_timestamp")))
        conn.execute("INSERT OR REPLACE INTO review_fetches VALUES (?,?)", (lid, snap_date))
        conn.commit()
