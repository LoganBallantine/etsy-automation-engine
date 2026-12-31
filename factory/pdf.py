"""Buyer PDFs: file 1 thanks and asks for a review, file 2 holds the Excel and Google Sheets buttons. Same look, our theme."""
import html
import tempfile
from pathlib import Path
from string import Template

from factory.brand import Theme

SHEETS_PLACEHOLDER = "[GOOGLE SHEETS LINK – added at release]"
EXCEL_PLACEHOLDER = "[EXCEL LINK – added at release]"
SHOP_URL = "https://www.etsy.com/shop/UntitledLedger"
REVIEW_URL = "https://www.etsy.com/your/purchases"
HERE = Path(__file__).resolve().parent


def _link(url: str, what: str) -> str:
    if not str(url).startswith("https://") or "[" in str(url):
        raise ValueError(f"placeholder or invalid {what} link: {url!r}")
    return html.escape(url)


def _render(theme: Theme, panel: str, panel_h: int, body: str, out: Path) -> Path:
    from playwright.sync_api import sync_playwright

    from factory.images import _page
    out = Path(out).resolve()
    base = Template((HERE / "templates" / "pdf_base.html").read_text()).substitute(panel_h=f"{panel_h}px", body=panel + body)
    doc = _page(theme, base).replace("html, body { width: 2700px; height: 2025px; overflow: hidden; }", "")
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        src = Path(tmp) / "doc.html"
        src.write_text(doc)
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.goto(src.as_uri())
        page.evaluate("document.fonts.ready")
        page.pdf(path=str(out), width="816px", height="1056px", print_background=True)
        browser.close()
    return out


def _panel(headline: str, sub: str, size: int = 92) -> str:
    return (f"<div class='panel'><div class='shop'>UntitledLedger</div><h1 style='font-size:{size}px;top:{76 + (92 - size) // 2}px'>{html.escape(headline)}</h1>"
            f"<div class='sub'>{html.escape(sub)}</div></div>")


def _step(n: int, text: str) -> str:
    return (f"<div style='flex:1;border:1px solid var(--soft);border-radius:16px;padding:16px 14px;background:#fff'>"
            f"<div style='width:30px;height:30px;border-radius:50%;background:var(--accent);color:#fff;font-weight:700;font-size:14px;"
            f"line-height:30px;margin:0 auto 10px'>{n}</div><div style='font-size:13px;line-height:1.45'>{text}</div></div>")


def review_pdf(theme: Theme, out: Path) -> Path:
    """Page 1: a thank you and a plain, honest review request, laid out as one card on the grey wall."""
    body = f"""
      <div class='card' style='top:354px;height:556px'>
        <div style='position:absolute;top:44px;left:70px;right:70px'>
          <div style='font-family:"Cormorant Garamond",serif;font-style:italic;font-size:35px;line-height:1.2'>A small shop like ours runs on orders like yours.</div>
          <div style='margin-top:14px;font-size:17px;line-height:1.7'>We hope this template makes life a little easier.</div>
          <div style='display:inline-block;margin-top:18px;background:var(--soft);border-radius:999px;padding:9px 22px;font-size:13px;letter-spacing:.04em'>Your Excel and Google Sheets buttons are on the next page &nbsp;&rarr;</div>
        </div>
        <div style='position:absolute;top:238px;left:60px;right:60px;border-top:1px solid var(--soft)'></div>
        <div style='position:absolute;top:268px;left:70px;right:70px'>
          <div style='font-family:"Cormorant Garamond",serif;font-size:31px;line-height:1.15'>Could you leave a short review?</div>
          <div style='margin-top:10px;font-size:14px;color:var(--muted);line-height:1.55'>It takes about a minute. Reviews help other people find us, and we read every one to see what to improve.</div>
        </div>
        <div style='position:absolute;top:376px;left:48px;right:48px;display:flex;gap:14px'>
          {_step(1, "Open Etsy and go to <b>Purchases</b>")}{_step(2, "Find this order")}{_step(3, "Select <b>Leave a review</b>")}
        </div>
        <div style='position:absolute;top:486px;left:0;right:0'>
          <a class='pill' href='{html.escape(REVIEW_URL)}'>Leave a review &nbsp;&rarr;</a>
          <div style='font-size:11px;color:var(--muted);margin-top:8px'>etsy.com/your/purchases</div>
        </div>
      </div>"""
    return _render(theme, _panel("Thank you", "for choosing UntitledLedger"), 300, body, out)


def templates_pdf(products: list[dict], theme: Theme, out: Path) -> Path:
    """Page 2: one Excel button and one Google Sheets button per product, on the same card as page 1.
    Each product: title, sheets_link, excel_link, preview (png or None). The layout is designed for one product."""
    from factory.images import _mac
    blocks = ["<div class='card' style='top:354px;height:556px'></div>"]
    for p in products:
        sheets, excel = _link(p["sheets_link"], "Google Sheets"), _link(p["excel_link"], "Excel")
        top = 392
        preview = ""
        if p.get("preview"):
            preview = (f"<div style='position:absolute;left:0;right:0;top:376px;height:230px'><div style='position:absolute;left:238px;top:0;"
                       f"transform:scale(.2);transform-origin:top left;width:1700px'>{_mac(Path(p['preview']), 0, 0, 1700)}</div></div>")
            top = 612
        col = lambda label, btn, href, note: (
            f"<div style='flex:1;border:1px solid var(--soft);border-radius:20px;padding:20px 16px 18px;background:#fff'>"
            f"<div style='font-size:11px;letter-spacing:.3em;text-transform:uppercase;color:var(--muted);font-weight:700;margin-bottom:14px'>{label}</div>"
            f"<a class='pill' href='{href}'>{btn}</a><div style='font-size:13px;line-height:1.5;margin-top:14px;color:var(--ink)'>{note}</div></div>")
        blocks.append(preview + f"""
          <div style='position:absolute;top:{top}px;left:0;right:0;font-family:"Cormorant Garamond",serif;font-size:33px'>{html.escape(p['title'])}</div>
          <div style='position:absolute;top:{top + 52}px;left:70px;right:70px;display:flex;gap:16px'>
            {col("Excel", "Download for Excel &nbsp;&darr;", excel, "Download the file and open it in Excel. If Excel asks, select <b>Enable Editing</b>.")}
            {col("Google Sheets", "Open in Google Sheets &nbsp;&rarr;", sheets, "Sign in to Google and select <b>Make a copy</b>. It saves to your own Drive. Use your copy, not the original.")}
          </div>
          <div style='position:absolute;top:{top + 228}px;left:0;right:0;font-size:14px;color:var(--muted)'>Start on the <b style='color:var(--ink)'>Start Here</b> tab. It takes about two minutes.</div>""")
    return _render(theme, _panel("Your templates are ready", "Pick the version you use. Both work the same.", 66), 300, "".join(blocks), out)


def combined(products: list[dict], theme: Theme, out: Path) -> Path:
    """The one buyer PDF: page 1 thank you and review request, page 2 the Excel and Google Sheets buttons."""
    import subprocess
    out = Path(out).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        one, two = Path(tmp) / "p1.pdf", Path(tmp) / "p2.pdf"
        review_pdf(theme, one)
        templates_pdf(products, theme, two)
        subprocess.run(["pdfunite", str(one), str(two), str(out)], check=True)
    return out
