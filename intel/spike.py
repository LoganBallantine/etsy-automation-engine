"""Step-1 access spike: which fields/endpoints the dev app can actually see."""
from etsy.client import Etsy, EtsyError

LISTING_FIELDS = ["views", "num_favorers", "tags", "original_creation_timestamp", "price"]
SHOP_FIELDS = ["transaction_sold_count", "review_count"]


def field_report(listing: dict, shop: dict) -> dict[str, bool]:
    r = {f: listing.get(f) is not None for f in LISTING_FIELDS}
    r.update({f"shop.{f}": shop.get(f) is not None for f in SHOP_FIELDS})
    return r


def resolve_shop(api: Etsy, name: str) -> dict:
    for s in api.get("/shops", shop_name=name).get("results", []):
        if s["shop_name"].lower() == name.lower():
            return s
    raise EtsyError(f"Shop not found: {name}")


def run(cfg) -> None:
    api = None
    for fmt in ("pair", "keystring"):
        try:
            candidate = Etsy(cfg.keystring, api_key_format=fmt)
            candidate.get("/openapi-ping")
            api = candidate
            print(f"x-api-key format that works: {fmt}  (set ETSY_API_KEY_FORMAT={fmt})")
            break
        except EtsyError as e:
            print(f"x-api-key format {fmt}: FAILED {e}")
    if api is None:
        return
    for name in cfg.tracked_shops:
        shop = resolve_shop(api, name)
        sid = shop["shop_id"]
        shop = api.get(f"/shops/{sid}")
        listing = (api.get(f"/shops/{sid}/listings/active", limit=1).get("results") or [{}])[0]
        print(f"\n{name} (shop_id {sid})")
        for k, ok in field_report(listing, shop).items():
            print(f"  {k:32} {'yes' if ok else 'MISSING'}")
        try:
            api.get(f"/shops/{sid}/reviews", limit=1)
            print("  reviews with api key only        yes")
        except EtsyError as e:
            print(f"  reviews with api key only        NO ({e})")
    try:
        me = Etsy(cfg.keystring, user_auth=True, api_key_format=cfg.api_key_format).get("/users/me")
        print(f"\nOAuth OK: user {me.get('user_id')} shop {me.get('shop_id')} (write scopes granted at login)")
    except Exception as e:
        print(f"\nOAuth check failed: {e}")
