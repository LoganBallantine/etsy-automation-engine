"""Create a DRAFT Etsy listing (hidden, unpublished) from out/products/<slug>/ and upload images, files and video.
Run: .venv/bin/python scripts/api_draft_listing.py paycheck-budget-simple --price 24.99"""
import os, sys, json, argparse, mimetypes
from pathlib import Path
sys.path.insert(0, os.getcwd())
from dotenv import dotenv_values
import etsy.client as c
def mp(path, field, **fields):
    """multipart tuples: Etsy rejects name/rank sent as plain form fields next to a file"""
    return {field: (path.name, open(path, "rb"), mimetypes.guess_type(path.name)[0] or "application/octet-stream"),
            **{k: (None, str(v)) for k, v in fields.items()}}


a = argparse.ArgumentParser(); a.add_argument("slug"); a.add_argument("--price", type=float, required=True); a.add_argument("--section", default="Budget Planners")
a = a.parse_args()
P = Path("out/products") / a.slug
state = P / "etsy.json"
E = dotenv_values(".env")
Cl = [getattr(c, n) for n in dir(c) if n[0].isupper() and isinstance(getattr(c, n), type) and "Error" not in n][0]
cl = Cl(E["ETSY_KEYSTRING"], user_auth=True, api_key_format=E["ETSY_API_KEY_FORMAT"])
sid = cl.get("/users/me")["shop_id"]
seo = json.loads((P / "seo.json").read_text())
if state.exists():
    sys.exit(f"already drafted: {state.read_text()}")
sec = next(s["shop_section_id"] for s in cl.get(f"/shops/{sid}/sections")["results"] if s["title"] == a.section)
body = {"title": seo["title"], "description": seo["description"], "price": a.price, "quantity": 999, "who_made": "i_did",
        "when_made": "2020_2026", "taxonomy_id": 12487, "type": "download", "is_supply": "false", "shop_section_id": sec,
        "tags": ",".join(seo["tags"]), "should_auto_renew": "true", "is_customizable": "false"}
lid = cl.post(f"/shops/{sid}/listings", data=body)["listing_id"]
state.write_text(json.dumps({"listing_id": lid, "shop_id": sid}))
print("draft", lid)
files = [P / f"{a.slug}.xlsx", P / "guide.pdf", P / "bonus-payday-reset-checklist.pdf", P / "tutorial.mp4"]
for i, f in enumerate(files, 1):
    cl.post(f"/shops/{sid}/listings/{lid}/files", files=mp(f, "file", name=f.name))
    print("file", f.name)
for i, f in enumerate(sorted((P / "images").glob("*.jpg")), 1):
    cl.post(f"/shops/{sid}/listings/{lid}/images", files=mp(f, "image", rank=i))
print("images done")
for v in ("listing.mp4", "tour.mp4"):  # shop rule: 20 images + 2 videos per listing (Etsy: 5-15 s each)
    cl.post(f"/shops/{sid}/listings/{lid}/videos", files=mp(P / v, "video", name=v))
print("videos done")
