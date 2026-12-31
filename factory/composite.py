"""Listing video: warm backdrop, a few feature chips fading in, a laptop playing the real recorded session, then a title card.
Layers are drawn at the image canvas (2700x2025) and scaled to the video size (1280x960, 4:3)."""
import html
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

from PIL import Image

from factory.brand import Theme, load_theme
from factory.images import _mac, _page

W, H = 1280, 960
CANVAS = (2700, 2025)
MAIN_S, END_S, FADE_S = 11.0, 3.5, 0.5
LAPTOP = dict(left=550, top=760, width=1600)
CAPS = "<div class='caps' style='position:absolute;top:96px;left:0;right:0;text-align:center;font-size:50px'>Excel &amp; Google Sheets</div>"
CLEAR = "<style>html,body{background:transparent!important}</style>"
BACKDROP = "<style>html,body{background:radial-gradient(ellipse at 50% 30%,#fff 0%,var(--bg) 48%,var(--soft) 100%)!important}</style>"
BLANK_PIXEL = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"


def _chip(text: str, row: int) -> str:
    return (f"<div class='chip' style='position:absolute;left:50%;top:{250 + row * 150}px;transform:translateX(-50%);font-size:56px;"
            f"white-space:nowrap;display:flex;gap:26px;align-items:center'><span style='display:inline-flex;width:66px;height:66px;border-radius:50%;"
            f"background:var(--ink);color:#fff;align-items:center;justify-content:center;font-size:42px'>✓</span>{html.escape(text)}</div>")


def _laptop() -> str:
    dummy = Path("/dummy.png")
    return "<style>.mac .screen{background:transparent!important}.mac .screen::after{display:none!important}</style>" + _mac(dummy, LAPTOP["left"], LAPTOP["top"], LAPTOP["width"]).replace(f"<img src='{dummy.as_uri()}'>", f"<img src='{BLANK_PIXEL}'>")


def _shot(page, theme: Theme, body: str, out: Path, transparent: bool) -> None:
    doc = _page(theme, (CLEAR if transparent else BACKDROP) + body)
    src = out.with_suffix(".html")
    src.write_text(doc)
    page.goto(src.as_uri())
    page.evaluate("document.fonts.ready")
    page.screenshot(path=str(out), omit_background=transparent)


def _scale(path: Path) -> None:
    Image.open(path).resize((W, H), Image.LANCZOS).save(path)


@lru_cache(maxsize=1)
def screen_rect() -> tuple[int, int, int, int]:
    """Where the laptop screen sits on the 1280x960 frame (even numbers, for ffmpeg)."""
    from playwright.sync_api import sync_playwright
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": CANVAS[0], "height": CANVAS[1]})
        src = Path(tmp) / "g.html"
        src.write_text(_page(load_theme("stone"), _laptop()))
        page.goto(src.as_uri())
        r = page.evaluate("(() => { const b = document.querySelector('.mac .screen').getBoundingClientRect(); return [b.x, b.y, b.width, b.height]; })()")
        browser.close()
    k = W / CANVAS[0]
    x, y, w, h = (int(round(v * k / 2)) * 2 for v in r)
    return x, y, w, h


def _layers(product, theme: Theme, tmp: Path) -> dict:
    from playwright.sync_api import sync_playwright
    chips = list(getattr(product, "VIDEO_CHIPS", []))[:3]
    badges = list(getattr(product, "BADGES", []))[:3]
    end_body = (CAPS + f"<div style='position:absolute;top:560px;left:200px;right:200px;text-align:center'>"
                f"<div style=\"font-family:'Cormorant Garamond',serif;font-weight:500;font-size:240px;line-height:1.02\">{html.escape(product.TITLE)}</div>"
                f"<div style='margin-top:70px'><span class='pill' style='background:var(--ink);font-size:46px;letter-spacing:.14em'>"
                f"{html.escape('  |  '.join(badges))}</span></div></div>")
    files = {"bg": tmp / "bg.png", "laptop": tmp / "laptop.png", "end": tmp / "end.png", "chips": [tmp / f"chip{i}.png" for i in range(len(chips))]}
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": CANVAS[0], "height": CANVAS[1]})
        _shot(page, theme, CAPS, files["bg"], False)
        _shot(page, theme, _laptop(), files["laptop"], True)
        _shot(page, theme, end_body, files["end"], False)
        for i, (text, p) in enumerate(zip(chips, files["chips"])):
            _shot(page, theme, _chip(text, i), p, True)
        browser.close()
    for p in [files["bg"], files["laptop"], files["end"], *files["chips"]]:
        _scale(p)
    x, y, w, h = screen_rect()  # the lid is opaque behind the screen: punch a hole so the recording shows through
    img = Image.open(files["laptop"]).convert("RGBA")
    img.paste((0, 0, 0, 0), (x, y, x + w, y + h))
    img.save(files["laptop"])
    return files


def _duration(p: Path) -> float:
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                                capture_output=True, text=True, check=True).stdout)


def speed_for(raw_seconds: float, start: float) -> float:
    """How much to speed the session up so what is left after trimming `start` seconds fits the main window."""
    return max(1.0, (raw_seconds - start) / (MAIN_S - 1.0))


def compose(raw: Path, product, theme: Theme, out: Path, start: float = 0.0) -> Path:
    """raw = the recorded session (any size). Output: 1280x960 mp4, silent, 14 s."""
    x, y, w, h = screen_rect()
    speed = speed_for(_duration(raw), start)
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        f = _layers(product, theme, tmp)
        n = len(f["chips"])
        ins = ["-loop", "1", "-t", str(MAIN_S), "-i", str(f["bg"]), "-ss", str(start), "-i", str(raw), "-loop", "1", "-t", str(MAIN_S), "-i", str(f["laptop"])]
        for p in f["chips"]:
            ins += ["-loop", "1", "-t", str(MAIN_S), "-i", str(p)]
        g = [f"[1:v]setpts=PTS/{speed:.4f},fps=30,scale={w}:{h},fade=t=in:st=0:d=0.5:color=white,tpad=stop_mode=clone:stop_duration=60[v]",
             f"[0:v][v]overlay={x}:{y}:shortest=1[a0]", "[a0][2:v]overlay=0:0[a1]"]
        for i in range(n):
            st = 1.0 + i * 2.6
            g += [f"[{3 + i}:v]format=rgba,fade=t=in:st={st}:d=0.4:alpha=1[c{i}]", f"[a{i + 1}][c{i}]overlay=0:0[a{i + 2}]"]
        g.append(f"[a{n + 1}]fps=30,format=yuv420p[out]")
        main = tmp / "main.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *ins, "-filter_complex", ";".join(g), "-map", "[out]", "-t", str(MAIN_S), str(main)], check=True)
        end = tmp / "end.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-t", str(END_S), "-i", str(f["end"]), "-vf", "fps=30,format=yuv420p", str(end)], check=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(main), "-i", str(end), "-filter_complex",
                        f"[0:v][1:v]xfade=transition=fade:duration={FADE_S}:offset={MAIN_S - FADE_S}[o]", "-map", "[o]", "-an",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)], check=True)
    return Path(out)
