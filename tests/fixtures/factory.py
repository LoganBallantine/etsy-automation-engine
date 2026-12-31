"""Builders for fake Etsy API payloads."""
import re

import responses

from etsy.client import BASE

FX_URL = "https://api.frankfurter.app/latest"


def listing(lid, shop_id=1, views=100, favs=10, price=1500, tags=("budget spreadsheet",), title=None, created=1_700_000_000):
    return {"listing_id": lid, "shop_id": shop_id, "title": title or f"Listing {lid}", "url": f"https://etsy.com/listing/{lid}",
            "original_creation_timestamp": created, "views": views, "num_favorers": favs, "tags": list(tags),
            "price": {"amount": price, "divisor": 100, "currency_code": "USD"},
            "images": [{"rank": 1, "url_570xN": f"https://img/{lid}.jpg"}]}


def buyer_price(price_cents, pct, active=True):
    now = 1_800_000_000 if active else 1_000_000_000
    disc = price_cents * (100 - pct) // 100
    return {"original_price": {"amount": price_cents, "divisor": 100, "currency_code": "USD"},
            "discounted_price": {"amount": disc, "divisor": 100, "currency_code": "USD"},
            "discount_percentage": pct, "has_discount": True,
            "discount_start_epoch": now - 86400, "discount_end_epoch": now + 86400}


def mock_shop(n_listings=3, reviews=(), sold=1000, review_count=50, fail_on_sort=None, name="TestShop", shop_id=1, sale=None):
    responses.get(BASE + "/shops", match=[responses.matchers.query_param_matcher({"shop_name": name})], json={"count": 1, "results": [{"shop_id": shop_id, "shop_name": name}]})
    responses.get(BASE + f"/shops/{shop_id}", json={"shop_id": shop_id, "shop_name": name, "url": "u",
                  "transaction_sold_count": sold, "review_count": review_count, "num_favorers": 7,
                  "listing_active_count": n_listings, "create_date": 1_600_000_000})
    all_listings = [listing(i, shop_id) for i in range(1, n_listings + 1)]

    def active(req):
        """Emulates Etsy for other shops: offset 0 only, max 100, different orders per sort_on."""
        import json as _j
        import random
        from urllib.parse import parse_qs, urlparse
        p = {k: v[0] for k, v in parse_qs(urlparse(req.url).query).items()}
        if p.get("offset", "0") != "0":
            return 400, {}, _j.dumps({"error": "Offset exceeds the maximum allowed for anonymous requests."})
        on = p.get("sort_on", "created")
        if on == fail_on_sort:
            return 400, {}, _j.dumps({"error": "boom"})
        order = list(all_listings)
        random.Random(on).shuffle(order) if on != "created" else None
        if p.get("sort_order") == "asc":
            order.reverse()
        return 200, {}, _j.dumps({"count": n_listings, "results": order[:100]})

    responses.add_callback(responses.GET, BASE + f"/shops/{shop_id}/listings/active", callback=active)

    def batch(req):
        import json as _j
        from urllib.parse import parse_qs, urlparse
        q = parse_qs(urlparse(req.url).query)
        ids = q["listing_ids"][0].split(",")
        out = []
        for i in ids:
            l = listing(int(i), shop_id)
            if sale and int(i) in sale and "BuyerPrice" in q.get("includes", [""])[0] and q.get("buyer_country") == ["US"]:
                l["buyer_price"] = buyer_price(1500, sale[int(i)])
            out.append(l)
        return 200, {}, _j.dumps({"count": len(ids), "results": out})

    responses.add_callback(responses.GET, BASE + "/listings/batch", callback=batch)
    def revs(req):
        import json as _j
        from urllib.parse import parse_qs, urlparse
        p = {k: int(v[0]) for k, v in parse_qs(urlparse(req.url).query).items() if k in ("min_created", "max_created")}
        inside = [r for r in reviews if p.get("min_created", 0) <= r["create_timestamp"] <= p.get("max_created", 10**12)]
        return 200, {}, _j.dumps({"count": len(inside), "results": inside[:100]})

    responses.add_callback(responses.GET, BASE + f"/shops/{shop_id}/reviews", callback=revs)
    responses.get(re.compile(re.escape(FX_URL) + ".*"), json={"base": "USD", "rates": {"NZD": 1.82, "AUD": 1.5}})


def review(lid, rating=5, text="Great", ts=1_700_000_100, shop_id=1):
    return {"shop_id": shop_id, "listing_id": lid, "rating": rating, "review": text, "language": "en", "create_timestamp": ts}
