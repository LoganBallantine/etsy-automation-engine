from engine import pricing


def resp(rate):
    return lambda url, timeout=None, **k: type("R", (), {"json": lambda s: {"rates": {"USD": rate}}, "raise_for_status": lambda s: None})()


def test_list_nzd_for_7_50_usd_at_0_5422_is_23_05():
    assert pricing.list_nzd(7.50, 0.5422) == 23.05


def test_target_is_median_minus_ten_percent_to_nearest_50c():
    assert pricing.target_after_sale_usd([8, 9, 10]) == 8.0
    assert pricing.target_after_sale_usd([13.0, 12.0, 20.0]) == 11.5


def test_show_has_nzd_beside_usd():
    assert pricing.show(7.5, 0.5422) == "US$7.50 (NZ$13.83)"


def test_bad_fx_returns_none():
    assert pricing.fx_usd_per_nzd(get=resp(0)) is None
    assert pricing.fx_usd_per_nzd(get=resp(None)) is None
    assert pricing.fx_usd_per_nzd(get=resp(0.70), last=0.5422) is None  # 29% jump
    assert pricing.fx_usd_per_nzd(get=resp(0.55), last=0.5422) == 0.55
    def boom(*a, **k): raise OSError
    assert pricing.fx_usd_per_nzd(get=boom) is None
