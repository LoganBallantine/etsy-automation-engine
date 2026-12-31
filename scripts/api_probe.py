"""Read-only sweep of every shop-level Etsy v3 GET we have scopes for. Run: .venv/bin/python scripts/api_probe.py"""
import os, sys, json
sys.path.insert(0, os.getcwd())
from dotenv import dotenv_values
import etsy.client as c
E = dotenv_values(".env")
Cl = [getattr(c, n) for n in dir(c) if n[0].isupper() and isinstance(getattr(c, n), type) and "Error" not in n][0]
cl = Cl(E["ETSY_KEYSTRING"], user_auth=True, api_key_format=E["ETSY_API_KEY_FORMAT"])
me = cl.get("/users/me"); sid = me["shop_id"]
for path in [f"/shops/{sid}", f"/shops/{sid}/sections", f"/shops/{sid}/listings", f"/shops/{sid}/listings/draft" , f"/shops/{sid}/receipts",
             f"/shops/{sid}/payments", f"/shops/{sid}/transactions", f"/shops/{sid}/reviews", f"/shops/{sid}/shipping-profiles",
             f"/shops/{sid}/policies/return", f"/shops/{sid}/readiness-state-definitions", f"/shops/{sid}/holiday-preferences",
             f"/shops/{sid}/production-partners", f"/shops/{sid}/economic-operators", f"/shops/{sid}/payment-account/ledger-entries"]:
    try:
        r = cl.get(path)
        n = r.get("count", "-") if isinstance(r, dict) else "-"
        print("OK ", path.replace(str(sid), "{shop}"), "count=", n)
    except Exception as e:
        print("ERR", path.replace(str(sid), "{shop}"), str(e)[:110])
