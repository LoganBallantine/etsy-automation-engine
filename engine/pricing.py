"""Price rule: undercut the competitors' median after-sale price by ~10%; the permanent 40% sale makes list = target / 0.60."""
import statistics

import requests

FX_URL = "https://api.frankfurter.dev/v1/latest?base=NZD&symbols=USD"
SALE_PCT = 40


def fx_usd_per_nzd(get=requests.get, last: float | None = None):
    """Live NZD->USD rate, or None when the feed is down, zero, or more than 15% from the last known rate."""
    try:
        r = get(FX_URL, timeout=15); r.raise_for_status()
        rate = r.json()["rates"]["USD"]
    except Exception:
        return None
    if not rate or rate <= 0 or (last and abs(rate - last) / last > 0.15):
        return None
    return float(rate)


def target_after_sale_usd(competitor_prices_usd: list[float]) -> float:
    return round(statistics.median(competitor_prices_usd) * 0.90 * 2) / 2


def list_nzd(after_sale_usd: float, fx: float) -> float:
    return round(after_sale_usd / fx / (1 - SALE_PCT / 100), 2)


def show(usd: float, fx: float) -> str:
    return f"US${usd:.2f} (NZ${usd / fx:.2f})"
