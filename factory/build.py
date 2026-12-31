"""End-to-end product build (Stage 1). Gate first: nothing else is generated unless the maths checks out."""
import datetime as dt
import json
import shutil
from pathlib import Path

from factory import verify
from factory.brand import ROOT, load_theme
from factory.products import REGISTRY

OUT = ROOT / "out" / "products"


def build(slug: str, theme_name: str = "stone", out_root: Path = OUT, assets: bool = True) -> dict:
    product = REGISTRY[slug]
    theme = load_theme(theme_name)
    folder = Path(out_root) / (slug if theme_name == "stone" else f"{slug}-{theme_name}")
    work = folder / "_work"
    if folder.exists():
        shutil.rmtree(folder)
    work.mkdir(parents=True)
    manifest = {"slug": slug, "theme": theme_name, "title": product.TITLE, "built": dt.datetime.now().isoformat(timespec="seconds"),
                "stage": 1, "gate": {}}

    def finish(status: str) -> dict:
        manifest["status"] = status
        (folder / "manifest.json").write_text(json.dumps(manifest, indent=2, default=str))
        return manifest

    sample = work / f"{slug}-sample.xlsx"
    book = product.build(sample, theme, product.FIXTURE)
    g = verify.gate(sample, product.expected(product.FIXTURE), book.formulas, book.labels)
    manifest["gate"]["fixture"] = {"ok": g.ok, "problems": g.problems}
    if not g.ok:
        return finish("failed")
    shipping = folder / f"{slug}.xlsx"
    book = product.build(shipping, theme, None)
    g = verify.gate(shipping, {}, book.formulas, book.labels)
    manifest["gate"]["blank"] = {"ok": g.ok, "problems": g.problems}
    if not g.ok:
        return finish("failed")
    if assets:
        from factory import images, render, review, seo, video
        from intel import config
        from intel.db import connect
        product.build(work / "render.xlsx", theme, getattr(product, "DEMO", product.FIXTURE), render=True)
        renders = render.tab_pngs(work / "render.xlsx", work / "renders")
        imgs = images.build(product, renders, theme, folder / "images")
        files = {"images": [p.name for p in imgs],
                 "listing_video": video.listing(imgs, folder / "listing.mp4").name,
                 "tour_video": video.tour(product, renders, theme, folder / "tour.mp4").name}
        if any(k == "pdf" for *_x, k in getattr(product, "BONUSES", [])):
            from factory import bonus
            files["bonus_pdf"] = bonus.checklist(product, theme, folder / "bonus-payday-reset-checklist.pdf").name
        sconn = connect(config.load().db_path)
        seo.refresh_trends(sconn, product)  # online: Google Trends for top tag candidates (cached 7 days)
        pack = seo.pack(sconn, product)
        (folder / "seo.json").write_text(json.dumps(pack, indent=2, ensure_ascii=False))
        manifest["files"], manifest["seo_status"] = files, pack["status"]
        finish("draft")
        review.write(folder, manifest, pack)
    return finish("draft")
