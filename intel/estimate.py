"""Sales estimation. Shop daily sales are EXACT (counter deltas); per-listing figures are ESTIMATES."""
import datetime as dt
import json
import logging
from dataclasses import dataclass

log = logging.getLogger(__name__)

# score_i = views*Δviews + favs*Δfavourites + reviews*Δreviews. Calibrate on own shop later.
ESTIMATOR_WEIGHTS = {"views": 1.0, "favs": 5.0, "reviews": 20.0}


@dataclass
class DayRow:
    date: str
    sales: int
    interpolated: bool


@dataclass
class MonthlyEst:
    sales_est: float
    revenue_est_usd: float | None
    revenue_est_nzd: float | None
    age_days: int
    basis: str  # 'tracked' | 'lifetime'


def _d(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


def ok_snapshots(conn, shop_id) -> list:
    return conn.execute(
        "SELECT s.* FROM shop_snapshots s JOIN runs r ON r.run_id = s.run_id "
        "WHERE s.shop_id=? AND r.status='ok' ORDER BY s.snap_date", (shop_id,)).fetchall()


def _delta(prev, cur) -> int:
    d = (cur["transaction_sold_count"] or 0) - (prev["transaction_sold_count"] or 0)
    if d < 0:
        log.warning("shop %s sold counter dropped %s on %s; clamped to 0", cur["shop_id"], d, cur["snap_date"])
        return 0
    return d


def shop_daily_sales(conn, shop_id) -> list[DayRow]:
    snaps, rows = ok_snapshots(conn, shop_id), []
    for prev, cur in zip(snaps, snaps[1:]):
        delta, k = _delta(prev, cur), (_d(cur["snap_date"]) - _d(prev["snap_date"])).days
        if k == 1:
            rows.append(DayRow(cur["snap_date"], delta, False))
            continue
        per = delta // k
        for i in range(1, k + 1):
            sales = per + (delta - per * k if i == k else 0)
            rows.append(DayRow((_d(prev["snap_date"]) + dt.timedelta(days=i)).isoformat(), sales, True))
    return rows


def _listings_on(conn, shop_id, date) -> dict:
    return {r["listing_id"]: r for r in conn.execute(
        "SELECT ls.* FROM listing_snapshots ls JOIN listings l USING(listing_id) "
        "WHERE l.shop_id=? AND ls.snap_date=?", (shop_id, date))}


def listing_lifetime_est(conn, shop_id, snap_date) -> dict[int, float]:
    shop = conn.execute("SELECT * FROM shop_snapshots WHERE shop_id=? AND snap_date=?",
                        (shop_id, snap_date)).fetchone()
    sold = shop["transaction_sold_count"] or 0
    ratio = sold / max(shop["review_count"] or 0, 1)
    ls = _listings_on(conn, shop_id, snap_date)
    est = {lid: r["review_count"] * ratio for lid, r in ls.items() if r["review_count"]}
    zero = {lid: (r["num_favorers"] or 0) for lid, r in ls.items() if not r["review_count"]}
    residual, favs = max(sold - sum(est.values()), 0), sum(zero.values())
    # Most of the residual belongs to retired listings, so 0-review listings get favs x the shop's
    # sales-per-favourite (measured on reviewed listings), capped so their total never exceeds the residual.
    reviewed_favs = sum(ls[lid]["num_favorers"] or 0 for lid in est)
    per_fav = sum(est.values()) / reviewed_favs if reviewed_favs else 0
    if per_fav:
        scale = min(1.0, residual / (per_fav * favs)) if favs else 1.0
        for lid, f in zero.items():
            est[lid] = f * per_fav * scale
    elif reviewed_favs:  # reviewed listings sold nothing -> 0-review listings get 0 too
        for lid in zero:
            est[lid] = 0
    else:
        for lid, f in zero.items():
            est[lid] = residual * f / favs if favs else (residual / len(zero))
    return est


def listing_daily_est(conn, shop_id, date) -> dict[int, float]:
    """Allocate the exact shop delta ending at `date` (since the previous ok snapshot) across listings."""
    snaps = ok_snapshots(conn, shop_id)
    idx = next((i for i, s in enumerate(snaps) if s["snap_date"] == date), None)
    if not idx:
        return {}
    prev, cur = snaps[idx - 1], snaps[idx]
    D = _delta(prev, cur)
    before, after = _listings_on(conn, shop_id, prev["snap_date"]), _listings_on(conn, shop_id, date)
    both = [lid for lid in after if lid in before]
    w = ESTIMATOR_WEIGHTS

    def pos(a, b):
        return max((a or 0) - (b or 0), 0)

    score = {lid: w["views"] * pos(after[lid]["views"], before[lid]["views"])
             + w["favs"] * pos(after[lid]["num_favorers"], before[lid]["num_favorers"])
             + w["reviews"] * pos(after[lid]["review_count"], before[lid]["review_count"]) for lid in both}
    if not sum(score.values()):
        score = {lid: after[lid]["num_favorers"] or 0 for lid in both}
    if not sum(score.values()):
        score = {lid: 1 for lid in both}
    total = sum(score.values()) or 1
    return {lid: D * s / total for lid, s in score.items()}


def _usd(amount, currency, rates) -> float | None:
    """None when the currency has no rate: never silently treat it as USD."""
    if currency == "USD":
        return amount
    return amount / rates[currency] if rates.get(currency) else None


def realised(row) -> float:
    """Price actually paid that day: the % off sale price when one was active, else list price."""
    return row["sale_amount"] if row["sale_amount"] is not None else row["price_amount"]


def listing_monthly_est(conn, shop_id) -> dict[int, MonthlyEst]:
    snaps = ok_snapshots(conn, shop_id)
    if not snaps:
        return {}
    last = snaps[-1]["snap_date"]
    rates = json.loads(conn.execute("SELECT rates_json FROM fx WHERE snap_date<=? ORDER BY snap_date DESC LIMIT 1",
                                    (last,)).fetchone()[0])
    tracked = (_d(last) - _d(snaps[0]["snap_date"])).days >= 30
    current = _listings_on(conn, shop_id, last)
    if tracked:
        cutoff = _d(last) - dt.timedelta(days=30)
        sales = {lid: 0.0 for lid in current}
        revenue = {lid: 0.0 for lid in current}  # each day's sales x that day's realised (sale) price
        for s in snaps:
            if _d(s["snap_date"]) > cutoff:
                day_rows = _listings_on(conn, shop_id, s["snap_date"])
                for lid, v in listing_daily_est(conn, shop_id, s["snap_date"]).items():
                    if lid in sales:
                        sales[lid] += v
                        r = day_rows.get(lid) or current[lid]
                        usd = _usd(realised(r), r["currency"], rates)
                        revenue[lid] = None if usd is None or revenue[lid] is None else revenue[lid] + v * usd
    else:
        lifetime = listing_lifetime_est(conn, shop_id, last)
    out = {}
    for lid, r in current.items():
        created = conn.execute("SELECT created_ts FROM listings WHERE listing_id=?", (lid,)).fetchone()[0] or 0
        age = max((_d(last) - dt.date.fromtimestamp(created)).days, 0)
        s = sales[lid] if tracked else lifetime.get(lid, 0) / max(age / 30.4, 1)
        if tracked:
            rev = revenue[lid]
        else:
            usd = _usd(realised(r), r["currency"], rates)
            rev = None if usd is None else s * usd
        nzd = None if rev is None or not rates.get("NZD") else rev * rates["NZD"]
        out[lid] = MonthlyEst(s, rev, nzd, age, "tracked" if tracked else "lifetime")
    return out
