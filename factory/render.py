"""Real renders of each visible tab: LibreOffice -> PDF (one page per tab, render-view print areas) -> PNG."""
import shutil
import subprocess
import tempfile
from pathlib import Path

import openpyxl
from PIL import Image, ImageChops

from factory.verify import RECALC_XCU, SOFFICE

PDFTOPPM = shutil.which("pdftoppm") or "/opt/homebrew/bin/pdftoppm"


class RenderError(Exception):
    pass


def visible_tabs(xlsx: Path) -> list[str]:
    wb = openpyxl.load_workbook(xlsx, read_only=True)
    return [ws.title for ws in wb.worksheets if ws.sheet_state == "visible"]


def _trim(path: Path, pad: int = 24) -> None:
    im = Image.open(path).convert("RGB")
    bbox = ImageChops.difference(im, Image.new("RGB", im.size, (255, 255, 255))).getbbox()
    if bbox:
        l, t, r, b = bbox
        im.crop((max(l - pad, 0), max(t - pad, 0), min(r + pad, im.width), min(b + pad, im.height))).save(path)


def tab_pngs(xlsx: Path, outdir: Path, dpi: int = 200) -> dict[str, Path]:
    """Build the workbook with render=True first, so each tab prints as exactly one page."""
    outdir, xlsx = Path(outdir).resolve(), Path(xlsx).resolve()  # absolute: images load renders via file:// URIs
    outdir.mkdir(parents=True, exist_ok=True)
    tabs = visible_tabs(xlsx)
    with tempfile.TemporaryDirectory() as prof, tempfile.TemporaryDirectory() as tmp:
        user = Path(prof) / "user"
        user.mkdir(parents=True)
        (user / "registrymodifications.xcu").write_text(RECALC_XCU)
        r = subprocess.run([SOFFICE, f"-env:UserInstallation=file://{prof}", "--headless", "--convert-to", "pdf",
                            "--outdir", tmp, str(xlsx)], capture_output=True, text=True, timeout=180)
        pdf = Path(tmp) / (Path(xlsx).stem + ".pdf")
        if r.returncode != 0 or not pdf.exists():
            raise RenderError(f"PDF export failed: {r.stderr[-300:]}")
        subprocess.run([PDFTOPPM, "-png", "-r", str(dpi), str(pdf), str(Path(tmp) / "page")], check=True, timeout=180)
        pages = sorted(Path(tmp).glob("page-*.png"), key=lambda p: int(p.stem.split("-")[-1]))
        if len(pages) != len(tabs):
            raise RenderError(f"expected {len(tabs)} pages (one per tab), got {len(pages)}: check render print areas")
        out = {}
        for tab, page in zip(tabs, pages):
            dest = outdir / f"{tab.lower().replace(' ', '-')}.png"
            shutil.move(str(page), dest)
            _trim(dest)
            out[tab] = dest
    return out
