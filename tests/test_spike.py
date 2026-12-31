from intel.spike import field_report

LISTING = {"views": 10, "num_favorers": 2, "tags": ["a"], "original_creation_timestamp": 1, "price": {"amount": 1}}
SHOP = {"transaction_sold_count": 5, "review_count": 1}


def test_field_report_all_present():
    assert all(field_report(LISTING, SHOP).values())


def test_field_report_flags_missing_views():
    lst = {k: v for k, v in LISTING.items() if k != "views"}
    r = field_report(lst, SHOP)
    assert r["views"] is False
    assert all(v for k, v in r.items() if k != "views")
