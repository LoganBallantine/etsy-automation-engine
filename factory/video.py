"""Listing videos (silent, Etsy strips audio, 5-15 s each): 10 s image slideshow + 14 s tab tour; captioned tutorial (no voice, real tab renders)."""
import html
import shutil
import subprocess
import tempfile
from pathlib import Path
from string import Template

from factory.brand import Theme

FFMPEG = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
W, H, FPS = 1920, 1440, 30
LISTING_SLIDES, LISTING_S = 5, 2.4   # 5 x 2.4 s - 4 x 0.5 s crossfades = 10 s
STEP_S, XFADE_S = 4.0, 0.5
TOUR_S = 3.2   # 5 tabs x 3.2 s - 4 x 0.5 s crossfades = 14 s (Etsy listing video max 15 s)


def _slideshow(stills: list[Path], out: Path, seconds: float, zoom: bool) -> Path:
    out = Path(out).resolve()
    args = [FFMPEG, "-y", "-loglevel", "error"]
    for s in stills:
        args += ["-loop", "1", "-framerate", str(FPS), "-t", str(seconds), "-i", str(s)]
    frames = int(seconds * FPS)
    chains = []
    for i in range(len(stills)):
        base = f"[{i}:v]scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=0xF4F1EC,setsar=1"
        if zoom:  # gentle push-in
            base += f",scale={W * 2}:{H * 2},zoompan=z='1+0.05*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS}"
        chains.append(f"{base},format=yuv420p[v{i}]")
    last, offset = "v0", seconds - XFADE_S
    for i in range(1, len(stills)):
        chains.append(f"[{last}][v{i}]xfade=transition=fade:duration={XFADE_S}:offset={offset:.3f}[x{i}]")
        last, offset = f"x{i}", offset + seconds - XFADE_S
    args += ["-filter_complex", ";".join(chains), "-map", f"[{last}]", "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p",
             "-r", str(FPS), "-movflags", "+faststart", str(out)]
    subprocess.run(args, check=True, timeout=600)
    return out


def listing(images: list[Path], out: Path) -> Path:
    return _slideshow(list(images)[:LISTING_SLIDES], out, LISTING_S, zoom=True)


def tour(product, renders: dict[str, Path], theme: Theme, out: Path) -> Path:
    """Second listing video: one real tab render per slide with a short caption. Uses product.TOUR, else TAB_CAPTIONS."""
    from playwright.sync_api import sync_playwright

    from factory.images import _page
    tpl = Template((Path(__file__).resolve().parent / "templates" / "tour.html").read_text())
    seq = (getattr(product, "TOUR", None) or list(product.TAB_CAPTIONS.items()))[:5]
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": W, "height": H})
        frames = []
        for n, (tab, caption) in enumerate(seq, 1):
            body = tpl.substitute(img=renders[tab].as_uri(), n=n, total=len(seq), caption=html.escape(caption))
            doc = _page(theme, body).replace("width: 2700px; height: 2025px", f"width: {W}px; height: {H}px")
            src = Path(tmp) / f"tour{n}.html"
            src.write_text(doc)
            page.goto(src.as_uri())
            page.evaluate("document.fonts.ready")
            png = Path(tmp) / f"tour{n}.png"
            page.screenshot(path=str(png))
            frames.append(png)
        browser.close()
        return _slideshow(frames, out, TOUR_S, zoom=False)


def fit_duration(src: Path, out: Path, lo: float = 5.0, hi: float = 15.0) -> Path:
    """Etsy listing videos run 5-15 s: speed a longer clip up to fit, re-encode as mp4 (silent)."""
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)],
                               capture_output=True, text=True, check=True).stdout)
    speed = max(1.0, dur / (hi - 0.5))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-an", "-vf", f"setpts=PTS/{speed:.4f},fps=30",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)], check=True)
    return out
