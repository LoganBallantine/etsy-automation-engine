"""Bonus deliverables (real files buyers get). Hormozi: tools and checklists beat extra training."""
import html
import tempfile
from pathlib import Path

from factory.brand import Theme


def checklist(product, theme: Theme, out: Path) -> Path:
    """One-page printable Payday Reset Checklist PDF in the brand style."""
    from playwright.sync_api import sync_playwright

    from factory.images import _page
    out = Path(out).resolve()
    rows = "".join(f"<div style='display:flex;gap:18px;align-items:flex-start;padding:14px 0;border-bottom:1px solid var(--soft)'>"
                   f"<div style='width:26px;height:26px;border:2.5px solid var(--accent);border-radius:7px;flex:none;margin-top:2px'></div>"
                   f"<div style='font-size:16px'><b style='color:var(--accent)'>{i}.</b> {html.escape(step)}</div></div>"
                   for i, step in enumerate(product.CHECKLIST, 1))
    body = f"""<div style='padding:64px 72px'>
      <div class='caps' style='font-size:12px'>untitledledger · bonus</div>
      <div style='font-family:"Cormorant Garamond",serif;font-size:48px;font-weight:500;margin:10px 0 4px'>Payday Reset Checklist</div>
      <div style='color:var(--muted);font-style:italic;margin-bottom:26px'>Ten minutes, every payday. Print it or keep it open next to your {html.escape(product.TITLE)}.</div>
      {rows}
      <div style='margin-top:30px;color:var(--muted);font-size:13px'>Date: ____________ &nbsp;&nbsp; Paycheck: ____________ &nbsp;&nbsp; Left to spend: ____________</div>
    </div>"""
    doc = _page(theme, body).replace("html, body { width: 2700px; height: 2025px; overflow: hidden; }", "")
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        src = Path(tmp) / "c.html"
        src.write_text(doc)
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.goto(src.as_uri())
        page.evaluate("document.fonts.ready")
        page.pdf(path=str(out), format="Letter", print_background=True)
        browser.close()
    return out
