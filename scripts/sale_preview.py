"""Draw the listing price card + banner + numbers from the product's own constants. Run: .venv/bin/python scripts/sale_preview.py [slug]"""
import os, sys
from pathlib import Path
sys.path.insert(0, os.getcwd())
from factory.products import REGISTRY  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

FX = 0.5504  # USD per NZD (2026-11-23 tracker); every US$ figure is shown beside its NZ$
P = REGISTRY[sys.argv[1] if len(sys.argv) > 1 else "paycheck-budget-simple"]
sale, lst, pct = P.PRICE_NZD_SALE, P.PRICE_NZD_LIST, P.SALE_PCT
usd = lambda n: f"US${n * FX:,.2f}"
take = lambda p: round(p - (p * 0.065 + p * 0.04 + 0.30 + 0.20 / FX), 2)  # 6.5% + 4% & NZ$0.30 payment + US$0.20 listing fee
offer = round(sale * 0.9, 2)
root = Path.cwd()
hero = (root / f"out/products/{P.SLUG}/images/01-hero.jpg").as_uri()
banner = (root / "brand/out/banner-3360x840.png").as_uri()
row = lambda a, b, c, bold="": f"<tr style='border-top:1px solid #eee;{bold}'><td style='padding:12px 0'>{a}</td><td>{b}</td><td>{c}</td></tr>"
html = f"""<html><body style='margin:0;background:#F7F5F1;font-family:-apple-system,Helvetica,Arial,sans-serif;color:#2B2A28;width:1400px'>
<div style='padding:28px 40px 10px'><div style='font-size:13px;letter-spacing:.2em;color:#8C857B;font-weight:700'>SHOP BANNER ({pct}% SALE)</div><img src='{banner}' style='width:1320px;margin-top:10px;border-radius:12px'></div>
<div style='display:flex;gap:36px;padding:20px 40px 40px'>
 <div style='width:420px;background:#fff;border-radius:14px;padding:14px;box-shadow:0 4px 16px rgba(0,0,0,.08)'><img src='{hero}' style='width:100%;border-radius:10px'>
  <div style='font-size:15px;margin:12px 4px 6px;color:#444'>{P.TITLE} for Excel and Google Sheets...</div>
  <div style='margin:0 4px 6px'><span style='font-size:22px;font-weight:700;color:#2E7D32'>NZ${sale:.2f}</span><span style='font-size:14px;color:#777;text-decoration:line-through;margin-left:8px'>NZ${lst:.2f}</span><span style='font-size:14px;color:#2E7D32;margin-left:6px'>({pct}% off)</span></div>
  <div style='font-size:13px;color:#8C857B;margin:0 4px 10px'>about {usd(sale)} <span style='text-decoration:line-through'>{usd(lst)}</span></div></div>
 <div style='flex:1;background:#fff;border-radius:14px;padding:26px 30px;box-shadow:0 4px 16px rgba(0,0,0,.08)'>
  <div style='font-size:13px;letter-spacing:.2em;color:#8C857B;font-weight:700;margin-bottom:14px'>THE NUMBERS (NZ$ with US$ beside, rate {FX})</div>
  <table style='width:100%;border-collapse:collapse;font-size:16px'><tr style='color:#8C857B;font-size:13px'><td></td><td>Buyer pays</td><td>You keep after fees*</td></tr>
   {row("Listed at (struck through)", f"NZ${lst:.2f} ({usd(lst)})", "n/a")}
   {row(f"After the {pct}% storewide sale", f"NZ${sale:.2f} ({usd(sale)})", f"NZ${take(sale):.2f} ({usd(take(sale))})", "font-weight:700")}
   {row("If a 10% targeted offer is sent on top", f"NZ${offer:.2f} ({usd(offer)})", f"NZ${take(offer):.2f} ({usd(take(offer))})")}</table>
  <div style='font-size:12px;color:#8C857B;margin-top:14px;line-height:1.5'>*Estimate: 6.5% Etsy fee, 4% + NZ$0.30 payment fee, US$0.20 listing fee (one-off, every 4 months). The sale is created by hand in Shop Manager > Marketing > Sales and discounts ({pct}%, all listings); there is no API for it. Keep Etsy's default 70% "interested shopper" offer off.</div></div></div></body></html>"""
tmp = root / "preview/_sale.html"; tmp.write_text(html)
with sync_playwright() as pw:
    b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 800}); pg.goto(tmp.as_uri()); pg.wait_for_timeout(600)
    pg.screenshot(path="preview/sale-preview.png", full_page=True); b.close()
tmp.unlink()
print(f"sale NZ${sale} ({usd(sale)}), take-home NZ${take(sale)} ({usd(take(sale))}); with 10% offer NZ${offer}, take-home NZ${take(offer)}")
