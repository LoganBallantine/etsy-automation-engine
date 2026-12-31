"""Cover-image walls (premium planner-cover feel: soft top-right light, diagonal light and shadow bands, fine grain, glossy floor).
Variants are reusable across products: `slate` is saved for the next product, `taupe` (light brown) is this one's cover.
Saved renders live in factory/assets/backgrounds/. Regenerate with: .venv/bin/python -m factory.backgrounds"""
from pathlib import Path

W, H = 2700, 2025
SAVED = Path(__file__).resolve().parent / "assets" / "backgrounds"

VARIANTS = {
    "slate": {"plate": "#C9CCD1", "stops": ("#A9ACB1", "#9B9EA4", "#8D9096", "#9FA2A8"), "shade": "0,0,0", "grain": ".4 .4 .42"},
    "taupe": {"plate": "#C9B8A3", "stops": ("#BBAA97", "#AD9B87", "#9D8B77", "#B2A08D"), "shade": "58,38,18", "grain": ".42 .36 .3"},
}


def wall_html(name: str) -> str:
    v = VARIANTS[name]
    a, b, c, d = v["stops"]
    return (f"<div style='position:absolute;inset:0;background:radial-gradient(ellipse 1300px 900px at 78% 10%, rgba(255,255,255,.34), rgba(255,255,255,0) 70%),"
            f"linear-gradient(118deg,{a} 0%,{b} 38%,{c} 66%,{d} 100%)'></div>"
            f"<div style='position:absolute;inset:0;filter:blur(30px);background:linear-gradient(112deg,transparent 0 17%,rgba({v['shade']},.11) 17.5% 23.5%,transparent 24% 43%,"
            f"rgba(255,255,255,.16) 43.5% 48.5%,transparent 49% 69%,rgba({v['shade']},.10) 69.5% 78%,transparent 78.5%)'></div>"
            f"<svg style='position:absolute;inset:0;opacity:.32;mix-blend-mode:multiply' width='{W}' height='{H}'><filter id='g'><feTurbulence type='fractalNoise' baseFrequency='.8' numOctaves='2' seed='4'/>"
            f"<feColorMatrix values='0 0 0 0 {v['grain'].split()[0]}  0 0 0 0 {v['grain'].split()[1]}  0 0 0 0 {v['grain'].split()[2]}  0 0 0 .22 0'/></filter><rect width='100%' height='100%' filter='url(#g)'/></svg>"
            f"<div style='position:absolute;left:0;right:0;bottom:0;height:520px;background:linear-gradient(180deg,rgba(255,255,255,0) 0%,rgba(255,255,255,.14) 100%)'></div>")


def render_all() -> list[Path]:
    from playwright.sync_api import sync_playwright
    SAVED.mkdir(parents=True, exist_ok=True)
    out = []
    with sync_playwright() as pw:
        b = pw.chromium.launch(); pg = b.new_page(viewport={"width": W, "height": H})
        for name in VARIANTS:
            tmp = SAVED / "_tmp.html"
            tmp.write_text(f"<html><body style='margin:0;width:{W}px;height:{H}px;position:relative;overflow:hidden'>{wall_html(name)}</body></html>")
            pg.goto(tmp.as_uri()); pg.wait_for_timeout(500)
            pg.screenshot(path=str(SAVED / f"{name}.png")); out.append(SAVED / f"{name}.png"); tmp.unlink()
        b.close()
    return out


if __name__ == "__main__":
    print(*render_all())
