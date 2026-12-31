import argparse
import json
import sys

from factory import build as F
from factory.products import REGISTRY


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="factory")
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="build a product (Stage 1 draft): gate, xlsx, renders, images, video, tutorial, PDF, SEO, review.html")
    b.add_argument("slug", choices=sorted(REGISTRY)); b.add_argument("--theme", default="stone")
    sub.add_parser("list", help="registered products and their latest build status")
    r = sub.add_parser("release", help="Stage 2: Google Sheet copy, real links, guide pages (needs `login` first)")
    r.add_argument("slug", choices=sorted(REGISTRY)); r.add_argument("--theme", default="stone")
    r.add_argument("--interaction", action="store_true", help="also record the interaction listing video (needs `interact-login` once)")
    sub.add_parser("interact-login", help="sign in to Google once in the recording Chrome profile")
    pb = sub.add_parser("publish", help="create/update the Etsy DRAFT from a release-ready product (dry run unless --apply)")
    pb.add_argument("slug", choices=sorted(REGISTRY)); pb.add_argument("--apply", action="store_true")
    ap = sub.add_parser("approve", help="make the draft public (needs both flags; Developer Mode must be off)")
    ap.add_argument("slug", choices=sorted(REGISTRY)); ap.add_argument("--yes-publish", action="store_true", required=True)
    ap.add_argument("--developer-mode-off", action="store_true", required=True)
    au = sub.add_parser("audit", help="check the listing description answers every buyer doubt (factory/sop.py)")
    au.add_argument("slug", choices=sorted(REGISTRY))
    nw = sub.add_parser("new", help="scaffold a new product module from product 1 and a signed-off spec")
    nw.add_argument("slug"); nw.add_argument("--spec", required=True)
    ct = sub.add_parser("contract", help="check a product module provides everything the factory needs (no TODO(spec) left)")
    ct.add_argument("slug", choices=sorted(REGISTRY))
    rp = sub.add_parser("reprice", help="hold each listing's USD after-sale price steady in NZD (dry run unless --apply)")
    rp.add_argument("--apply", action="store_true")
    sub.add_parser("login", help="one-time Google login (drive.file); token goes to the Keychain")
    a = p.parse_args(argv)
    if a.cmd == "new":
        from factory.products import _scaffold
        print(_scaffold.new(a.slug, a.spec))
    elif a.cmd == "contract":
        from factory.products import contract
        probs = contract.check(REGISTRY[a.slug])
        print("\n".join(probs) if probs else "contract ok")
        return 1 if probs else 0
    elif a.cmd == "reprice":
        from engine import pricing
        from factory import publish, reprice
        cl = publish.client(); sid = cl.get("/users/me")["shop_id"]
        fx = pricing.fx_usd_per_nzd()
        for c in reprice.run(cl, sid, reprice.listings_from_registry(cl, sid), fx, apply=a.apply):
            print(f"{c['slug']}: NZ${c['old']:.2f} -> NZ${c['new']:.2f} ({c['change_pct']:+.1f}%)" + ("" if a.apply else "  (dry run)"))
        if fx is None:
            print("fx rate unavailable or suspicious: nothing changed")
    elif a.cmd == "login":
        from factory import gauth
        gauth.login()
    elif a.cmd in ("publish", "approve"):
        from factory import publish
        product, folder = REGISTRY[a.slug], F.OUT / a.slug
        problems = publish.preflight(folder)
        if a.cmd == "publish" and not a.apply:
            print("DRY RUN (nothing sent to Etsy). Use --apply to create/update the draft.")
            print(f"price NZ${product.PRICE_NZD_LIST:.2f} (sale price NZ${product.PRICE_NZD_SALE:.2f} after {product.SALE_PCT}% off)")
            print("files:", [f.name for f in publish.file_set(folder)])
            imgs, vids = publish.media_set(folder)
            print(f"images: {len(imgs)}  videos: {[v.name for v in vids]}")
            for p in problems:
                print("  PROBLEM:", p)
            return 1 if problems else 0
        if problems:
            for p in problems:
                print("  PROBLEM:", p)
            return 1
        cl = publish.client()
        sid = cl.get("/users/me")["shop_id"]
        if a.cmd == "publish":
            lid = publish.sync_draft(cl, sid, folder, product)
            probs = publish.verify_draft(cl, sid, lid, folder, product)
            print(f"draft listing {lid}: https://www.etsy.com/your/shops/me/listing-editor/edit/{lid}")
            for p in probs:
                print("  READ-BACK PROBLEM:", p)
            return 1 if probs else 0
        import json as _json
        lid = _json.loads(publish.state_path(folder).read_text())["listing_id"]
        publish.approve(cl, sid, lid, folder, product, developer_mode_off=a.developer_mode_off, log=F.OUT.parent / "publish.log")
        print(f"listing {lid} is now ACTIVE")
    elif a.cmd == "audit":
        from factory import seo, sop
        left = sop.audit(seo.description(REGISTRY[a.slug]))
        print("every buyer doubt is answered" if not left else "UNANSWERED: " + ", ".join(left))
        return 1 if left else 0
    elif a.cmd == "interact-login":
        from factory import interact
        interact.login()
    elif a.cmd == "release":
        from factory import release
        m = release.run(a.slug, a.theme, interaction=a.interaction)
        print(json.dumps({k: m.get(k) for k in ("slug", "status", "sheets_link", "excel_link")}, indent=1))
        if m["status"] != "release-ready":
            for k, v in m["gate"].items():
                for prob in v.get("problems", []):
                    print(f"  {k}: {prob}")
            return 1
    elif a.cmd == "build":
        from factory.products import contract
        probs = contract.check(REGISTRY[a.slug])
        if probs:
            print("product module is not ready:\n  " + "\n  ".join(probs))
            return 1
        m = F.build(a.slug, a.theme)
        print(json.dumps({k: m.get(k) for k in ("slug", "status", "seo_status")}, indent=1))
        if m["status"] == "failed":
            for k, v in m["gate"].items():
                for prob in v["problems"]:
                    print(f"  {k}: {prob}")
            return 1
    else:
        for slug in sorted(REGISTRY):
            mf = F.OUT / slug / "manifest.json"
            status = json.loads(mf.read_text())["status"] if mf.exists() else "not built"
            print(f"{slug:28} {status}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
