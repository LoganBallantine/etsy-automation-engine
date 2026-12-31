"""review.html: every asset on one local page, so Logan can check a product before Plan 3 uploads it."""
import html
import json
from pathlib import Path


def write(folder: Path, manifest: dict, seo: dict) -> Path:
    e = html.escape
    imgs = "".join(f"<figure><img src='images/{n}'><figcaption>{e(n)}</figcaption></figure>" for n in manifest["files"]["images"])
    tags = "".join(f"<span class='tag'>{e(t)}</span>" for t in seo["tags"])
    gate = "".join(f"<li><b>{k}</b>: {'passed' if v['ok'] else 'FAILED'} {e('; '.join(v['problems']))}</li>" for k, v in manifest["gate"].items())
    folder = Path(folder)
    vids = " ".join(f"<video src='{n}' controls muted loop style='max-width:480px'></video>" for n in ("interaction.mp4", "listing.mp4", "tour.mp4") if (folder / n).exists())
    pdfs = "".join(f"<li><a href='{n.name}'>{e(n.name)}</a></li>" for n in sorted(folder.glob("*.pdf")))
    ready = manifest.get("status") == "release-ready"
    banner = ("<div class='banner' style='background:#3F6B4A'>RELEASE-READY: Google Sheet, Excel download and PDFs built. Not uploaded to Etsy.</div>" if ready else
              "<div class='banner'>DRAFT: run the release step (Google Sheet, Excel download, PDFs). Not ready to upload.</div>")
    doc = f"""<!doctype html><html><head><meta charset='utf-8'><title>Review: {e(manifest['title'])}</title><style>
body{{font:15px/1.5 -apple-system,system-ui,sans-serif;background:#F4F1EC;color:#2B2A28;margin:0;padding:32px;max-width:1400px;margin:auto}}
.banner{{background:#8A3B2E;color:#fff;padding:12px 18px;border-radius:10px;font-weight:700}}
h1{{font-family:Georgia,serif;font-weight:400;font-size:40px;margin:18px 0 4px}} h2{{font-family:Georgia,serif;font-weight:400;margin-top:36px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:16px}} figure{{margin:0}}
img,video{{width:100%;border-radius:10px;box-shadow:0 6px 20px rgba(0,0,0,.08);background:#fff}} figcaption{{font-size:12px;color:#8C857B}}
.tag{{display:inline-block;background:#E7E1D7;border-radius:999px;padding:4px 12px;margin:3px}}
pre{{white-space:pre-wrap;background:#fff;padding:18px;border-radius:10px}} @media (max-width:600px){{body{{padding:16px}}}}
</style></head><body>
{banner}
<h1>{e(manifest['title'])}</h1><div>Theme: {e(manifest['theme'])} · built {e(manifest['built'])}</div>
<h2>Checks</h2><ul>{gate}<li><b>SEO</b>: {e(seo['status'])}</li></ul>
<p>Optional real-Excel spot check: open <a href='{e(manifest['slug'])}.xlsx'>{e(manifest['slug'])}.xlsx</a> in Excel on your Mac.</p>
<h2>Listing images ({len(manifest['files']['images'])})</h2><div class='grid'>{imgs}</div>
<h2>Listing videos</h2>{vids}
<h2>PDFs (buyers see them in this order)</h2><ul>{pdfs}</ul>
<h2>SEO</h2><p><b>Title</b> ({len(seo['title'])}/140): {e(seo['title'])}</p><p><b>Tags</b> ({len(seo['tags'])}/13): {tags}</p>
<p><b>Description</b> (draft, humanizer pass pending)</p><pre>{e(seo['description'])}</pre>
</body></html>"""
    out = Path(folder) / "review.html"
    out.write_text(doc)
    return out
