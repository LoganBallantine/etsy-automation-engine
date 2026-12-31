"""Month-end reminder: the sale name, month and banner swap. Etsy has no API for sales or banners, so Logan does it by hand."""
import calendar
import datetime as dt
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BANNERS = ROOT / "brand" / "banners"
SALES = [("January", "NEWYEAR40"), ("February", "VALENTINES40"), ("March", "SPRING40"), ("April", "EASTER40"),
         ("May", "MOTHERSDAY40"), ("June", "FATHERSDAY40"), ("July", "SUMMER40"), ("August", "BACKTOSCHOOL40"),
         ("September", "FALLRESET40"), ("October", "HALLOWEEN40"), ("November", "BLACKFRIDAY40"), ("December", "XMAS40")]


def reminder(today: dt.date):
    last = calendar.monthrange(today.year, today.month)[1]
    if not (last - 2 <= today.day < last):
        return None  # the two days before month end (a second chance if the first is missed)
    n = today.month % 12  # index of next month
    month, code = SALES[n]
    banner = next(BANNERS.glob(f"{n + 1:02d}-*.png"))
    text = (f"Time to swap the sale for {month}.\n"
            f"1. Shop Manager > Marketing > Sales and discounts: end the current sale, create {code} at 40% off all items, name it {code}.\n"
            f"2. Upload the new shop banner (attached): {banner.name}.\n"
            f"3. Listing descriptions say \"Storewide sale now on: {code}\" for each live listing: tell me and I will update them.")
    return text, banner


if __name__ == "__main__":
    from engine import tg
    r = reminder(dt.date.today())
    if r:
        tg.send(r[0], photo=r[1])
