"""Hold each listing's USD after-sale price steady by adjusting its NZD list price as the exchange rate moves. Dry run by default."""
import datetime as dt
import json
from pathlib import Path

from engine import pricing
from factory import publish

MIN_CHANGE_PCT = 2.0
LOG = Path(__file__).resolve().parents[1] / "out" / "reprice.log"


def plan(listings: list[dict], fx: float) -> list[dict]:
    out = []
    for l in listings:
        new = pricing.list_nzd(l["usd_target"], fx)
        pct = round((new - l["old_nzd"]) / l["old_nzd"] * 100, 2)
        if abs(pct) >= MIN_CHANGE_PCT:
            out.append({"listing_id": l["listing_id"], "slug": l["slug"], "old": l["old_nzd"], "new": new, "change_pct": pct})
    return out


def _log(log: Path, line: str) -> None:
    Path(log).parent.mkdir(parents=True, exist_ok=True)
    with open(log, "a") as fh:
        fh.write(f"{dt.datetime.now().isoformat(timespec='seconds')} {line}\n")


def run(client, shop_id: int, listings: list[dict], fx, *, apply: bool, log: Path = LOG) -> list[dict]:
    if fx is None:
        _log(log, "SKIPPED: bad or missing fx rate, nothing changed")
        return []
    changes = plan(listings, fx)
    for c in changes:
        target = next(l["usd_target"] for l in listings if l["listing_id"] == c["listing_id"])
        _log(log, f"{c['slug']} {'APPLIED' if apply else 'would change'} NZ${c['old']:.2f} -> NZ${c['new']:.2f} ({c['change_pct']:+.1f}%) holds {pricing.show(target, fx)}")
        if apply:
            publish.set_price(client, c["listing_id"], c["new"])
    return changes


def listings_from_registry(client, shop_id: int) -> list[dict]:
    from factory.products import REGISTRY
    out = []
    for slug, m in REGISTRY.items():
        st = publish.state_path(Path("out/products") / slug)
        if not st.exists():
            continue
        lid = json.loads(st.read_text())["listing_id"]
        inv = client.get(f"/listings/{lid}")
        out.append({"listing_id": lid, "slug": slug, "old_nzd": publish._amount(inv["price"]), "usd_target": m.USD_TARGET_AFTER_SALE})
    return out
