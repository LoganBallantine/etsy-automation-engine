"""Stage 2: turn a Stage 1 draft into a release-ready product (Google Sheet copy, Excel download, real links, two PDFs)."""
import json
from pathlib import Path

import openpyxl

from factory import build as F
from factory import composite, gauth, gsheet, interact, pdf, review, verify
from factory.brand import load_theme
from factory.products import REGISTRY

PLACEHOLDERS = (pdf.SHEETS_PLACEHOLDER, pdf.EXCEL_PLACEHOLDER, "added at release")
PDF_FILE = "thank-you-and-your-templates.pdf"


def find_placeholders(folder: Path, slug: str) -> list[str]:
    """Every buyer-facing file that still carries placeholder link text."""
    texts = {}
    wb = openpyxl.load_workbook(folder / f"{slug}.xlsx")
    texts[f"{slug}.xlsx"] = " ".join(str(c.value) for ws in wb for row in ws.iter_rows() for c in row if isinstance(c.value, str))
    texts["seo.json"] = json.dumps(json.loads((folder / "seo.json").read_text()), ensure_ascii=False)
    import subprocess
    texts[PDF_FILE] = subprocess.run(["pdftotext", str(folder / PDF_FILE), "-"], capture_output=True, text=True, check=True).stdout
    return [f"placeholder in {name}: {ph}" for name, t in texts.items() for ph in PLACEHOLDERS if ph in t]


def _gate_sheet(sheets, sid: str, xlsx: Path, expected: dict) -> verify.GateResult:
    feats = verify.xlsx_features(xlsx)
    snap = gsheet.read_back(sheets, sid, feats, cells=[ref for ref, _ in expected.values()])
    return verify.sheets_gate(snap, expected, feats)


def run(slug: str, theme_name: str = "stone", *, services=None, out_root: Path = F.OUT, interaction: bool = False) -> dict:
    drive, sheets = services or gauth.services()  # raises LoginRequired before anything is built or written
    product, theme = REGISTRY[slug], load_theme(theme_name)
    manifest = F.build(slug, theme_name, out_root)
    if manifest["status"] == "failed":
        return manifest
    folder = Path(out_root) / (slug if theme_name == "stone" else f"{slug}-{theme_name}")
    work, shipping = folder / "_work", folder / f"{slug}.xlsx"

    def finish(ok: bool, problems: list[str], extra: dict | None = None) -> dict:
        manifest["gate"]["sheets"] = {"ok": ok, "problems": problems}
        if ok:
            manifest.update(stage=2, status="release-ready", **(extra or {}))
        (folder / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str))
        if ok:
            review.write(folder, manifest, json.loads((folder / "seo.json").read_text()))
        return manifest

    # 1. values gate on a throwaway copy of the fixture build
    tmp_id = gsheet.upload(drive, work / f"{slug}-sample.xlsx", f"{product.TITLE} (gate copy)")
    try:
        g = _gate_sheet(sheets, tmp_id, work / f"{slug}-sample.xlsx", product.expected(product.FIXTURE))
    finally:
        drive.files().delete(fileId=tmp_id).execute()
    if not g.ok:
        return finish(False, g.problems)

    # 2. the real, blank, shareable Sheet (same id on every re-run, so the buyer link never changes)
    id_file = Path(out_root) / f"{folder.name}.sheets.json"
    existing = json.loads(id_file.read_text())["id"] if id_file.exists() else None
    sid = gsheet.upload(drive, shipping, product.TITLE, existing_id=existing)
    id_file.write_text(json.dumps({"id": sid}))
    gsheet.polish_charts(sheets, sid)
    g = _gate_sheet(sheets, sid, shipping, {})
    if not g.ok:
        return finish(False, g.problems)
    gsheet.share_view_only(drive, sid)

    # 3. the Excel file as a plain download, then the two PDFs and the placeholder scan
    xl_file = Path(out_root) / f"{folder.name}.excel.json"
    xl_existing = json.loads(xl_file.read_text())["id"] if xl_file.exists() else None
    xl_id = gsheet.upload_file(drive, shipping, f"{product.TITLE}.xlsx", existing_id=xl_existing)
    xl_file.write_text(json.dumps({"id": xl_id}))
    gsheet.share_view_only(drive, xl_id)
    link, excel = gsheet.copy_link(sid), gsheet.download_link(xl_id)
    preview = work / "renders" / "dashboard.png"
    pdf.combined([{"title": product.TITLE, "sheets_link": link, "excel_link": excel, "preview": preview if preview.exists() else None}],
                 theme, folder / PDF_FILE)
    left = find_placeholders(folder, slug)
    if left:
        return finish(False, left)
    extra = {"sheets_id": sid, "sheets_link": link, "excel_id": xl_id, "excel_link": excel}
    if interaction:
        extra["interaction_video"] = _interaction(drive, sheets, product, sid, folder)
    return finish(True, [], extra)


def _interaction(drive, sheets, product, sid: str, folder: Path) -> str:
    """Record typing/ticking on a throwaway copy of the shipped Sheet (never the real one), fit to Etsy's 5-15 s."""
    copy_id = drive.files().copy(fileId=sid, body={"name": product.TITLE}, fields="id").execute()["id"]
    try:
        today = gsheet.sheet_today(sheets, copy_id)
        raw = interact.record(f"https://docs.google.com/spreadsheets/d/{copy_id}/edit", interact.script_for(product, today))
        composite.compose(raw.path, product, load_theme("stone"), folder / "interaction.mp4", start=raw.start)
    finally:
        drive.files().delete(fileId=copy_id).execute()
    return "interaction.mp4"
