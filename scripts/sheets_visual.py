"""Screenshot every tab of the paycheck Sheet as a buyer sees it (blank and with demo data) after the release polish. Run: .venv/bin/python scripts/sheets_visual.py"""
import os, sys, tempfile
from pathlib import Path
sys.path.insert(0, os.getcwd())
from factory import gauth, gsheet, interact
from factory.brand import load_theme
from matrix_cases import P
from playwright.sync_api import sync_playwright

drive, sheets = gauth.services(); theme = load_theme("stone")
out = Path("preview/sheets"); out.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory() as t, sync_playwright() as pw:
    ctx = interact._launch(pw, interact.PROFILE, headless=True, viewport={"width": 1500, "height": 900})
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    for label, fx in (("blank", None), ("demo", P.DEMO)):
        path = Path(t) / f"{label}.xlsx"; P.build(path, theme, fx)
        sid = gsheet.upload(drive, path, f"visual {label}")
        try:
            gsheet.polish_charts(sheets, sid)
            for s in sheets.spreadsheets().get(spreadsheetId=sid, fields="sheets(properties(title,sheetId,hidden))").execute()["sheets"]:
                p = s["properties"]
                if p.get("hidden"): continue
                page.goto(f"https://docs.google.com/spreadsheets/d/{sid}/edit#gid={p['sheetId']}")
                page.wait_for_selector("#t-name-box", timeout=60000); page.wait_for_timeout(2500)
                page.screenshot(path=str(out / f"{label}-{p['title'].lower().replace(' ', '-')}.png"))
        finally:
            drive.files().delete(fileId=sid).execute()
    ctx.close()
print("done")
