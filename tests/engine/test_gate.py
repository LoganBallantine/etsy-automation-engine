from engine import gate

OK = dict(top3_revenue_usd=[2500, 2200, 2100], units_per_month=300, gaps=[{"theme": "no mobile view", "count": 6}],
          rebuildable=True, uncontested=False)


def c(**kw):
    return {**OK, **kw}


def test_gate_passes_three_listings_over_2000():
    assert gate.check(OK) == []


def test_gate_fails_closed_when_revenue_missing():
    assert gate.check(c(top3_revenue_usd=[])) and gate.check(c(top3_revenue_usd=[3000, 2500])) and gate.check(c(top3_revenue_usd=None))


def test_gate_exception_allows_1296_when_units_real_and_uncontested():
    low = c(top3_revenue_usd=[1296, 1250, 1100], units_per_month=170, uncontested=True)
    assert gate.check(low) == []
    assert gate.check({**low, "uncontested": False})
    assert gate.check({**low, "units_per_month": 20})
    assert gate.check({**low, "units_per_month": None})


def test_gate_fails_without_gap_or_unrebuildable():
    assert gate.check(c(gaps=[])) and gate.check(c(rebuildable=False))


def test_units_per_month_is_revenue_over_price():
    assert gate.units_per_month(1296, 7.5) == 172.8
    assert gate.units_per_month(0, 7.5) == 0 and gate.units_per_month(100, 0) is None
