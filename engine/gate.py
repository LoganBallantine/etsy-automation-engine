"""Research gate: a candidate must prove demand, have a buyer gap and be rebuildable by looking. Fails closed."""
MIN_REVENUE = 2000        # each of the top 3 competing listings, US$/month (estimated)
FLOOR_REVENUE = 1000      # Logan's exception floor: lower is fine when units are real and the niche is uncontested
MIN_UNITS = 60            # "units are real": paid sales per month for the one template


def units_per_month(revenue_usd: float, price_usd: float):
    return None if not price_usd else round(revenue_usd / price_usd, 1)


def check(cand: dict) -> list[str]:
    rev = cand.get("top3_revenue_usd") or []
    why = []
    if len(rev) < 3:
        why.append("need revenue estimates for the top 3 competing listings")
    elif min(rev) < MIN_REVENUE:
        units = cand.get("units_per_month")
        if not (min(rev) >= FLOOR_REVENUE and cand.get("uncontested") and units is not None and units >= MIN_UNITS):
            why.append(f"top 3 listings must each earn US${MIN_REVENUE}+/mo (lowest {min(rev):.0f}); the lower-figure exception needs "
                       f"uncontested niche and {MIN_UNITS}+ units/month")
    if not cand.get("gaps"):
        why.append("no buyer gap found to build in")
    if not cand.get("rebuildable"):
        why.append("cannot rebuild confidently by looking")
    return why
