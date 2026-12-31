"""Practice run: set shop text + sections through the Etsy API, then read back. Run: .venv/bin/python scripts/api_shop_setup.py"""
import os, sys
sys.path.insert(0, os.getcwd())
from dotenv import dotenv_values
import etsy.client as c
E = dotenv_values(".env")
Cl = [getattr(c, n) for n in dir(c) if n[0].isupper() and isinstance(getattr(c, n), type) and "Error" not in n][0]
cl = Cl(E["ETSY_KEYSTRING"], user_auth=True, api_key_format=E["ETSY_API_KEY_FORMAT"])
sid = cl.get("/users/me")["shop_id"]
TEXT = {
    "title": "Calm spreadsheet templates for Excel and Google Sheets",
    "announcement": "Instant download. Works in Excel and Google Sheets. Questions? Message me and I'll reply within a day.",
    "digital_sale_message": ("Thanks for your order. Your files are under You, then Purchases and reviews, then Download files. "
                             "Open the PDF first: its second page has your Excel and Google Sheets buttons. Logan, UntitledLedger"),
}
assert len(TEXT["title"]) <= 55, len(TEXT["title"])
cl.put(f"/shops/{sid}", data=TEXT)
have = {s["title"] for s in cl.get(f"/shops/{sid}/sections")["results"]}
for name in ["Budget Planners", "Business Tools", "Bundles"]:
    if name not in have:
        cl.post(f"/shops/{sid}/sections", data={"title": name})
sh = cl.get(f"/shops/{sid}")
print({k: sh.get(k) for k in TEXT})
print([s["title"] for s in cl.get(f"/shops/{sid}/sections")["results"]])
