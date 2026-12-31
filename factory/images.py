"""Listing images (2700x2025 JPG), v2: what winning listings use, done calmer and cleaner.
Hero: logos in the platform line, one promise, drawn devices on a cover wall (factory/backgrounds.py), 3 best-selling badges.
Feature images: real renders with the exact cells outlined (rebuilt per image), side bullets and a badge."""
import html
import tempfile
from pathlib import Path
from string import Template

from factory import backgrounds
from factory.brand import FONT_DIR, Theme

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
W, H = 2700, 2025
DEFAULT_FAQ = [
    ("Do I need Excel?", "No. It works in Google Sheets too, which is free."),
    ("Do I need to install fonts?", "No. Everything uses fonts already built into Excel and Google Sheets."),
    ("Can I change the categories?", "Yes. Nothing is locked, so you can rename and add your own."),
    ("Is this a physical item?", "No. It's an instant digital download. Nothing ships."),
]


def _esc(s: str) -> str:
    return html.escape(str(s))


PLATE_COLOR = "#C9CCD1"  # set per product from its cover wall in build(): light brown for taupe, light grey for slate


def _plate_css() -> str:
    """White page, a plate in the cover wall's colour peeking round the device only."""
    return (f"<style>body{{background:#FFFFFF!important}}.tablet{{box-shadow:0 0 0 28px {PLATE_COLOR},0 34px 80px rgba(30,34,42,.22)!important}}"
            "</style>")


def _page(theme: Theme, body: str, plate: bool = True) -> str:
    css = Template((HERE / "templates" / "base.css").read_text()).substitute(
        font_dir=FONT_DIR.as_uri(), bg=theme.bg, ink=theme.ink, muted=theme.muted, accent=theme.accent, soft=theme.soft,
        pop=theme.pop)
    return f"<!doctype html><html><head><meta charset='utf-8'><style>{css}</style></head><body>{_plate_css() if plate else ''}{body}</body></html>"


def _platform(size: int = 96) -> str:
    return (f"<div class='platform'><img style='height:{size}px' src='{(ASSETS / 'logos/excel.svg').as_uri()}'>"
            f"<span class='caps'>Excel &amp; Google Sheets</span>"
            f"<img style='height:{size}px' src='{(ASSETS / 'logos/sheets.svg').as_uri()}'></div>")


def _mac(img: Path, left: int, top: int, width: int) -> str:
    return (f"<div class='mac' style='left:{left}px;top:{top}px;width:{width}px'><div class='lid'><div class='screen'>"
            f"<img src='{img.as_uri()}'></div></div><div class='deck'></div></div>")


def _iphone(img: Path, left: int, top: int, w: int = 360, h: int = 740) -> str:
    return (f"<div class='iphone' style='left:{left}px;top:{top}px;width:{w}px;height:{h}px'><div class='bezel'>"
            f"<div class='island'></div><div class='glass'><img src='{img.as_uri()}' style='margin-top:64px'></div></div></div>")


def _tablet(img: Path, left: int, top: int, width: int = 1280, height: int = 1026) -> str:
    """One fixed frame size on every feature image (consistent across the listing); the render fills it from the top."""
    return (f"<div class='tablet' style='left:{left}px;top:{top}px;width:{width}px;height:{height}px'><div class='glass' "
            f"style='height:100%'><img src='{img.as_uri()}' style='width:100%;height:auto;display:block'></div></div>")  # full width, never cropped sideways


def _badge(text: str, extra_cls: str = "pop", style: str = "") -> str:
    """Round badge; long words get a smaller size so nothing touches the circle."""
    longest = max(len(w) for w in str(text).split())
    size = 46 if longest <= 7 else 40 if longest <= 9 else 34
    return f"<div class='badge {extra_cls}' style='font-size:{size}px;{style}'>{_esc(text)}</div>"


def _wordmark() -> str:
    return "<div class='wordmark'>untitledledger</div>"


def _bullets(items: list[str]) -> str:
    return "".join(f"<div class='bullet'><div class='tick'>✓</div><div>{_esc(x)}</div></div>" for x in items)


def _hero(p, r, theme) -> str:
    dash = r["Dashboard"]
    chips = "".join(f"<span class='chip'>{_esc(x.strip())}</span>" for x in p.HERO_FIT.split("·"))
    badges = "".join(_badge(b) for b in p.BADGES[:3])
    pills = []
    if getattr(p, "EDITION", ""):
        pills.append(f"<span class='pill' style='background:var(--pop);font-size:40px;letter-spacing:.1em'>✓ {_esc(p.EDITION.upper())}</span>")
    if getattr(p, "BONUSES", None):
        pills.append(f"<span class='pill' style='background:var(--ink);font-size:40px;letter-spacing:.1em'>+{len(p.BONUSES)} FREE BONUSES</span>")
    canvas = ("<style>.title{color:#fff}.line{color:#F4F5F6!important}.caps{color:rgba(255,255,255,.9)!important}.footer{color:#fff!important}"
              ".wordmark{color:rgba(255,255,255,.85)!important}</style>" + backgrounds.wall_html(getattr(p, "COVER_WALL", "slate")))
    return _page(theme, f"""{canvas}
      <div class='top center' style='top:90px'>{_platform()}
        <div class='title' style='margin-top:36px'>{_esc(p.TITLE)}</div>
        <div class='line' style='margin-top:22px;color:var(--ink);font-size:66px'>{_esc(p.HERO_PROMISE)}</div>
        <div class='chips' style='margin-top:84px'>{chips}</div>
        <div style='margin-top:44px;display:flex;gap:26px;justify-content:center'>{''.join(pills)}</div></div>
      {_mac(dash, 630, 900, 1270)}
      {_iphone(dash, 1735, 1068, 340, 700)}
      <div class='badges' style='top:860px;right:110px'>{badges}</div>
      <div class='footer' style='bottom:112px'>Instant download</div>
      <div class='wordmark' style='bottom:36px'>untitledledger</div>""", plate=False)


def _callout(p, theme, img: Path, headline: str, sub: str, bullets: list[str], badge: str, eyebrow: str) -> str:
    """Words on the left, vertically centred on the tablet, with real space before it (text right edge 140px short of the plate)."""
    return _page(theme, f"""
      <style>.textcol .bullet{{font-size:52px;margin-bottom:36px}}</style>
      <div style='position:absolute;left:150px;top:176px;bottom:0;width:1000px;display:flex;flex-direction:column;justify-content:center'>
        <div class='textcol'>
          <div class='caps'>{_esc(eyebrow)}</div>
          <div class='h2' style='margin:30px 0 30px;font-size:136px'>{_esc(headline)}</div>
          <div class='line' style='color:var(--ink);font-size:52px;margin-bottom:56px'>{_esc(sub)}</div>
          {_bullets(bullets)}
        </div></div>
      {_tablet(img, 1320, 587)}
      {_wordmark()}""")


def _steps(p, r, theme) -> str:
    cards = "".join(f"""<div class='card' style='flex:1;padding:56px;display:flex;flex-direction:column;align-items:center;gap:34px;text-align:center'>
        <div class='num'>{i + 1}</div><div style='font-size:54px;line-height:1.25;min-height:136px'>{_esc(text)}</div>
        <div style='flex:1;width:100%;border-radius:20px;border:2px solid var(--soft);overflow:hidden;background:#fff'>
        <img src='{r[tab].as_uri()}' style='width:100%;display:block'></div></div>"""
                    for i, (tab, text) in enumerate(p.STEPS))
    return _page(theme, f"""<div class='top center' style='top:120px'><div class='caps'>How it works</div>
        <div class='h2' style='margin-top:22px'>Set up in three steps</div></div>
      <div style='position:absolute;top:470px;bottom:200px;left:150px;right:150px;display:flex;gap:60px'>{cards}</div>
      {_wordmark()}""")


def _what_you_get(p, r, theme) -> str:
    tabs = [t for t in p.TABS if not t.startswith("_")]
    grid = "".join(f"<div class='card' style='padding:34px 40px;font-size:52px;display:flex;gap:24px;align-items:center'>"
                   f"<div class='tick'>✓</div><span class='serif' style='font-size:66px'>{_esc(t)}</span></div>" for t in tabs)
    files = "".join(f"<div style='font-size:50px;margin-bottom:26px'>→ {_esc(f)}</div>" for f in p.INCLUDED)
    return _page(theme, f"""<div class='top center' style='top:140px'><div class='caps'>What you get</div>
        <div class='h2' style='margin-top:26px'>{len(tabs)} tabs, ready to use</div></div>
      <div style='position:absolute;left:150px;top:560px;width:1150px;display:grid;grid-template-columns:1fr 1fr;gap:30px'>{grid}</div>
      <div style='position:absolute;left:150px;top:1420px;width:1150px'><div class='caps' style='margin-bottom:30px'>You'll receive</div>{files}</div>
      {_mac(r['Dashboard'], 1480, 760, 1060)}
      {_wordmark()}""")


def _fit_for(p, theme) -> str:
    def card(item):
        a, b, *stat = item
        big = (f"<div class='serif' style='font-size:190px;line-height:1;color:var(--accent)'>{_esc(stat[0])}</div>"
               f"<div class='caps' style='margin:14px 0 34px'>paychecks a year</div>") if stat else ""
        return (f"<div class='card' style='padding:60px;text-align:center;display:flex;flex-direction:column;justify-content:center'>{big}"
                f"<div class='serif' style='font-size:88px'>{_esc(a)}</div>"
                f"<div style='font-size:50px;color:var(--muted);margin-top:20px'>{_esc(b)}</div></div>")
    return _page(theme, f"""<div class='top center' style='top:120px'><div class='caps'>Made for you</div>
        <div class='h2' style='margin-top:22px'>{_esc(p.FIT_HEADLINE)}</div></div>
      <div style='position:absolute;left:170px;right:170px;top:470px;bottom:200px;display:grid;grid-template-columns:1fr 1fr;grid-auto-rows:1fr;gap:56px'>{''.join(card(x) for x in p.FIT_FOR)}</div>
      {_wordmark()}""")


def _start_here(p, r, theme) -> str:
    return _page(theme, f"""<div class='top center' style='top:150px'><div class='caps'>Guidance built in</div>
        <div class='h2' style='margin-top:26px'>A Start Here tab walks you through it</div>
        <div class='line' style='margin-top:26px'>Steps, what's automatic and quick answers, right inside the file</div></div>
      {_mac(r['Start Here'], 560, 720, 1580)}
      {_wordmark()}""")


def _compat(p, theme) -> str:
    def card(logo, name, notes, pill):
        lines = "".join(f"<div style='font-size:50px;margin-top:22px'><span style='color:var(--accent);font-weight:700'>✓</span> {_esc(n)}</div>" for n in notes)
        return (f"<div class='card' style='width:1020px;padding:70px'><div style='display:flex;align-items:center;gap:40px'>"
                f"<img src='{(ASSETS / logo).as_uri()}' style='height:170px'><div class='serif' style='font-size:92px'>{name}</div></div>{lines}"
                f"<div style='margin-top:44px;border:3px solid var(--soft);border-radius:24px;padding:26px 34px;font-size:46px'>{_esc(pill)}</div></div>")
    return _page(theme, f"""<div class='top center' style='top:120px'><div class='caps'>Works where you do</div>
        <div class='h2' style='margin-top:22px'>Designed to fit your setup</div>
        <div class='line' style='margin-top:22px;color:var(--ink)'>Computer, tablet or phone (setup is easiest on a computer)</div></div>
      <div style='position:absolute;top:560px;left:190px;right:190px;display:flex;justify-content:space-between'>
        {card('logos/excel.svg', 'Microsoft Excel', ['Works online and offline', 'Microsoft 365 and Excel 2021 or newer', 'Mac and Windows'], 'Familiar Excel workspace, nothing new to learn')}
        {card('logos/sheets.svg', 'Google Sheets', ['Free with a Google account', 'Open it in any browser', 'Edit on your phone with the app'], 'Share it with a partner and edit together')}</div>
      <div class='card' style='position:absolute;left:190px;right:190px;top:1500px;padding:44px 60px;font-size:50px;text-align:center'>
        Fully editable. No fonts to install, no add-ons, no macros. Edit in your browser on Mac or PC, or on the go in the Google Sheets or Excel app.</div>
      <div style='position:absolute;left:0;right:0;bottom:150px;text-align:center;font-size:40px;color:var(--muted)'>Older Excel versions (2019 and earlier) may not show every chart the same way.</div>
      {_wordmark()}""")


def _faq(p, theme) -> str:
    cards = "".join(f"<div class='card' style='padding:60px 64px'><div style='font-size:56px;font-weight:700;margin-bottom:26px'>Q: {_esc(q)}</div>"
                    f"<div style='font-size:50px;line-height:1.35'><b style='color:var(--accent)'>A:</b> {_esc(a)}</div></div>"
                    for q, a in getattr(p, "FAQ", DEFAULT_FAQ)[:4])
    return _page(theme, f"""<div class='top center' style='top:120px'><div class='caps'>Questions</div>
        <div class='h2' style='margin-top:22px'>Is this right for you?</div>
        <div class='line' style='margin-top:22px;color:var(--ink)'>{_esc(getattr(p, 'FAQ_INTRO', 'Everything you need to know before you buy.'))}</div></div>
      <div style='position:absolute;left:170px;right:170px;top:620px;display:grid;grid-template-columns:1fr 1fr;gap:56px'>{cards}</div>
      <div style='position:absolute;left:0;right:0;bottom:150px;text-align:center;font-size:52px'><b>Not sure it fits?</b> Message us on Etsy and we'll help you choose.</div>
      {_wordmark()}""")


def _bonuses(p, r, theme, tmp: Path) -> str:
    """Real previews: the checklist PDF's first page and the bonus tab's render."""
    import subprocess
    from factory import bonus
    previews = {}
    for n, _d, kind in p.BONUSES:
        if kind == "pdf":
            pdf = bonus.checklist(p, theme, tmp / "bonus.pdf")
            subprocess.run(["pdftoppm", "-png", "-r", "110", "-f", "1", "-l", "1", str(pdf), str(tmp / "bonus")], check=True)
            previews[n] = next(tmp.glob("bonus*.png"))
        else:
            previews[n] = r.get("Savings") or r["Dashboard"]
    cards = "".join(f"<div class='card' style='padding:56px;flex:1;display:flex;flex-direction:column;gap:26px;overflow:hidden'>"
                    f"<div><span class='pill' style='background:var(--pop)'>FREE BONUS</span></div>"
                    f"<div class='serif' style='font-size:84px'>{_esc(n)}</div>"
                    f"<div style='font-size:46px;color:var(--muted);line-height:1.3'>{_esc(d)}</div>"
                    f"<div style='flex:1;min-height:0;border:2px solid var(--soft);border-radius:20px;overflow:hidden;background:#fff'>"
                    f"<img src='{previews[n].resolve().as_uri()}' style='width:100%;display:block'></div></div>" for n, d, _k in p.BONUSES)
    return _page(theme, f"""<div class='top center' style='top:120px'><div class='caps'>Included free</div>
        <div class='h2' style='margin-top:22px'>Bonuses with every order</div></div>
      <div style='position:absolute;left:170px;right:170px;top:470px;bottom:210px;display:flex;gap:70px'>{cards}</div>
      {_wordmark()}""")


def _dash_variants(p, theme, tmp: Path, variants: list[tuple[str, dict]]) -> list[tuple[str, Path]]:
    """Real Dashboard renders of the demo data with one setting changed each (theme, currency...)."""
    from factory import render as R
    out = []
    for i, (label, change) in enumerate(variants):
        xlsx = tmp / f"var{len(list(tmp.glob('var*.xlsx')))}.xlsx"
        p.build(xlsx, theme, dict(getattr(p, "DEMO", p.FIXTURE), **change), render=True)
        out.append((label, R.tab_pngs(xlsx, tmp / xlsx.stem)["Dashboard"]))
    return out


def _tiles(items: list[tuple[str, Path]], height: int) -> str:
    return "".join(f"<div style='text-align:center'><div class='card' style='padding:22px;overflow:hidden;height:{height}px'>"
                   f"<img src='{img.as_uri()}' style='width:100%'></div><div class='serif' style='font-size:64px;margin-top:22px'>{_esc(n)}</div></div>"
                   for n, img in items)


def _personalize(p, theme, tmp: Path) -> str:
    """Real renders of the Dashboard in all 4 themes + the name greeting."""
    from factory.brand import PALETTES
    tiles = _tiles(_dash_variants(p, theme, tmp, [(n, {"theme": n}) for n in PALETTES]), 640)
    pills = "".join(f"<div class='card' style='padding:30px 40px;font-size:46px;display:flex;gap:22px;align-items:center'>"
                    f"<div class='tick'>✓</div>{_esc(x)}</div>" for x in p.PERSONALIZE)
    return _page(theme, f"""<div class='top center' style='top:120px'><div class='caps'>Make it yours</div>
        <div class='h2' style='margin-top:22px'>Your name, your colors</div>
        <div class='line' style='margin-top:20px;color:var(--ink)'>Type your name on Setup and your Dashboard greets you. Pick a theme in one click.</div></div>
      <div style='position:absolute;left:150px;right:150px;top:540px;display:grid;grid-template-columns:repeat(4,1fr);gap:46px'>{tiles}</div>
      <div style='position:absolute;left:150px;right:150px;top:1400px;display:grid;grid-template-columns:1fr 1fr;gap:30px'>{pills}</div>
      {_wordmark()}""")


def _international(p, theme, tmp: Path) -> str:
    shown = [("US dollar", "$"), ("Euro", "€"), ("British pound", "£")]
    tiles = _tiles(_dash_variants(p, theme, tmp, [(n, {"currency": c}) for n, c in shown]), 500)
    cur = "".join(f"<span class='chip' style='font-size:50px;padding:14px 34px'>{_esc(c)}</span>" for c in p.INTERNATIONAL["currencies"])
    pay = "".join(f"<span class='chip'>{_esc(x)}</span>" for x in p.INTERNATIONAL["pay"])
    return _page(theme, f"""<div class='top center' style='top:120px'><div class='caps'>Works wherever you live</div>
        <div class='h2' style='margin-top:22px'>Your currency, your pay cycle</div></div>
      <div style='position:absolute;left:170px;right:170px;top:470px;display:grid;grid-template-columns:repeat(3,1fr);gap:56px'>{tiles}</div>
      <div style='position:absolute;left:0;right:0;top:1250px;text-align:center'><div class='caps' style='margin-bottom:28px'>{len(p.CURRENCIES)} currency symbols</div>
        <div style='display:flex;flex-wrap:wrap;gap:22px;justify-content:center;padding:0 200px'>{cur}</div></div>
      <div style='position:absolute;left:0;right:0;top:1580px;text-align:center'><div class='caps' style='margin-bottom:28px'>Every pay schedule</div>
        <div class='chips' style='flex-wrap:wrap'>{pay}</div></div>
      {_wordmark()}""")


def _highlighted(p, theme: Theme, tab: str, ranges: list[str], tmp: Path, n: int) -> Path:
    """Rebuild the sample workbook with the exact cells outlined, then render that real tab."""
    from factory import render as R
    xlsx = tmp / f"hl{n}.xlsx"
    p.build(xlsx, theme, getattr(p, "DEMO", p.FIXTURE), render=True, highlight=(tab, ranges))
    return R.tab_pngs(xlsx, tmp / f"hl{n}")[tab]


def pages(p, renders: dict[str, Path], theme: Theme, tmp: Path) -> list[tuple[str, str]]:
    """Up to 20 images (Etsy's limit), strongest first. Product-specific images appear only if the product has them."""
    sig = p.SIGNATURE
    out = [("hero", _hero(p, renders, theme)),
           ("signature", _callout(p, theme, _highlighted(p, theme, sig["tab"], sig["ranges"], tmp, 0), sig["headline"],
                                  sig["sub"], sig["bullets"], sig["badge"], "The best part")),
           ("what-you-get", _what_you_get(p, renders, theme))]
    if getattr(p, "BONUSES", None):
        out.append(("bonuses", _bonuses(p, renders, theme, Path(tmp))))
    if getattr(p, "PERSONALIZE", None):
        out.append(("make-it-yours", _personalize(p, theme, tmp)))
    out += [("steps", _steps(p, renders, theme)), ("made-for", _fit_for(p, theme))]
    if getattr(p, "INTERNATIONAL", None):
        out.append(("international", _international(p, theme, Path(tmp))))
    for i, (tab, c) in enumerate(p.CALLOUTS.items(), 1):
        img = _highlighted(p, theme, tab, c["ranges"], tmp, i)
        out.append((f"tab-{tab.lower().replace(' ', '-')}",
                    _callout(p, theme, img, c["headline"], c["sub"], c["bullets"], c["badge"], f"Inside the {tab} tab")))
    for j, c in enumerate(getattr(p, "EXTRA_CALLOUTS", []), 1):
        img = _highlighted(p, theme, c["tab"], c["ranges"], tmp, 100 + j)
        out.append((f"feature-{j}", _callout(p, theme, img, c["headline"], c["sub"], c["bullets"], c["badge"], c["eyebrow"])))
    tail = [("start-here", _start_here(p, renders, theme)), ("compatibility", _compat(p, theme)), ("faq", _faq(p, theme))]
    out = out[:20 - len(tail)] + tail
    return [(f"{i:02d}-{name}", doc) for i, (name, doc) in enumerate(out, 1)]


def build(p, renders: dict[str, Path], theme: Theme, outdir: Path) -> list[Path]:
    from playwright.sync_api import sync_playwright
    global PLATE_COLOR
    PLATE_COLOR = backgrounds.VARIANTS[getattr(p, "COVER_WALL", "slate")]["plate"]
    outdir = Path(outdir).resolve()
    html_dir = outdir / "_html"
    html_dir.mkdir(parents=True, exist_ok=True)
    files = []
    with tempfile.TemporaryDirectory() as tmp:
      docs = pages(p, renders, theme, Path(tmp))  # before our browser: bonus PDF opens its own
      with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        for name, doc in docs:
            src = html_dir / f"{name}.html"
            src.write_text(doc)
            page.goto(src.as_uri())
            page.wait_for_load_state("networkidle")
            page.evaluate("document.fonts.ready")
            out = outdir / f"{name}.jpg"
            page.screenshot(path=str(out), type="jpeg", quality=90, clip={"x": 0, "y": 0, "width": W, "height": H})
            files.append(out)
        browser.close()
    return files
