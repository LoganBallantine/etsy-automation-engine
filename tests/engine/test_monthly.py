import datetime as dt

from engine import monthly

D = dt.date


def test_reminder_only_on_last_two_days():
    assert monthly.reminder(D(2026, 12, 29)) is not None and monthly.reminder(D(2026, 12, 30)) is not None and monthly.reminder(D(2026, 12, 31)) is None
    assert monthly.reminder(D(2026, 12, 15)) is None
    assert monthly.reminder(D(2026, 2, 26)) is not None and monthly.reminder(D(2026, 2, 25)) is None  # Feb 2026 has 28 days


def test_reminder_names_next_month_sale_and_attaches_banner():
    text, banner = monthly.reminder(D(2026, 12, 30))
    assert "NEWYEAR40" in text and "January" in text and banner.name == "01-january-newyear40.png" and banner.exists()
    text, banner = monthly.reminder(D(2027, 1, 30))
    assert "VALENTINES40" in text and banner.name == "02-february-valentines40.png"


def test_reminder_lists_the_manual_steps():
    text, _ = monthly.reminder(D(2026, 12, 30))
    assert "Shop Manager" in text and "40%" in text and "banner" in text.lower()
