"""Publisher: turn a release-ready product folder into ONE Etsy draft listing, kept in sync. Never goes public by itself."""
import json
import mimetypes
from pathlib import Path

MAX_FILE = 20 * 1024 * 1024  # Etsy: 5 downloadable files max, 20 MB each
VIDEOS = ("interaction.mp4", "listing.mp4")  # Etsy: 5-15 s each; tour.mp4 is not used
PDF_FILE = "thank-you-and-your-templates.pdf"  # one PDF: page 1 thank you + review, page 2 the template buttons
FILE_HEAD = (PDF_FILE,)


class PublishError(Exception):
    pass


def file_set(folder: Path) -> list[Path]:
    folder = Path(folder)
    xlsx = sorted(folder.glob("*.xlsx"))
    bonus = sorted(folder.glob("bonus-*.pdf"))
    return [folder / n for n in FILE_HEAD if (folder / n).exists()] + xlsx + bonus


def media_set(folder: Path) -> tuple[list[Path], list[Path]]:
    folder = Path(folder)
    return sorted((folder / "images").glob("*.jpg")), [folder / v for v in VIDEOS if (folder / v).exists()]


def preflight(folder: Path) -> list[str]:
    """Everything that must be true before a listing is built or changed. Empty list = ready."""
    folder, problems = Path(folder), []
    try:
        m = json.loads((folder / "manifest.json").read_text())
        if m.get("status") != "release-ready" or m.get("stage") != 2:
            problems.append(f"not release-ready (status {m.get('status')!r}, stage {m.get('stage')!r}): run `factory release` first")
    except FileNotFoundError:
        problems.append("no manifest.json: build and release the product first")
    try:
        seo = json.loads((folder / "seo.json").read_text())
    except FileNotFoundError:
        return problems + ["no seo.json"]
    if len(seo["title"]) > 140:
        problems.append(f"title is {len(seo['title'])} characters (max 140)")
    if len(seo["tags"]) != 13 or any(len(t) > 20 for t in seo["tags"]):
        problems.append("need exactly 13 tags of 20 characters or fewer")
    if "[" in seo["title"] + seo["description"]:
        problems.append("placeholder text '[' left in the title or description")
    imgs, vids = media_set(folder)
    if len(imgs) != 20:
        problems.append(f"need 20 images, found {len(imgs)}")
    if len(vids) != 2:
        problems.append(f"need 2 videos, found {len(vids)}")
    files = file_set(folder)
    if not files or len(files) > 5:
        problems.append(f"need 1-5 downloadable files, found {len(files)}")
    problems += [f"{f.name} is over 20 MB" for f in files if f.stat().st_size > MAX_FILE]
    return problems


def state_path(folder: Path) -> Path:
    """Beside the product folder, not inside it: every build deletes the folder, and the listing id must outlive that."""
    folder = Path(folder)
    return folder.parent / f"{folder.name}.etsy.json"


def listing_payload(product, seo: dict, section_id: int) -> dict:
    return {"title": seo["title"], "description": seo["description"], "price": product.PRICE_NZD_LIST, "quantity": 999,
            "who_made": "i_did", "when_made": "2020_2026", "taxonomy_id": product.TAXONOMY_ID, "type": "download",
            "is_supply": "false", "shop_section_id": section_id, "tags": ",".join(seo["tags"]),
            "should_auto_renew": "true", "is_customizable": "false"}


ID_KEY = {"images": "listing_image_id", "files": "listing_file_id", "videos": "video_id"}  # Etsy's id field per media kind
LIST_PATH = {"images": "/listings/{lid}/images", "files": "/shops/{sid}/listings/{lid}/files", "videos": "/listings/{lid}/videos"}


def _part(path: Path, field: str, **fields) -> dict:
    """multipart tuples: Etsy rejects name/rank sent as plain form fields next to a file."""
    return {field: (path.name, open(path, "rb"), mimetypes.guess_type(path.name)[0] or "application/octet-stream"),
            **{k: (None, str(v)) for k, v in fields.items()}}


def client(env_file: str = ".env"):
    from dotenv import dotenv_values

    import etsy.client as c
    E = dotenv_values(env_file)
    return c.Etsy(E["ETSY_KEYSTRING"], user_auth=True, api_key_format=E["ETSY_API_KEY_FORMAT"])


def _replace(cl, sid: int, lid: int, kind: str, uploads: list) -> None:
    """Swap one kind of media for the new set without breaking Etsy's rules: never zero images, never over the cap
    (20 images, 5 files, 2 videos). Keep one old item, delete the rest, upload all but the last new item, drop the keeper,
    then upload the last one. A re-run after a failure treats whatever is on the draft as 'old', so it self-repairs."""
    old = [i[ID_KEY[kind]] for i in cl.get(LIST_PATH[kind].format(sid=sid, lid=lid))["results"]]
    drop = lambda i: cl.delete(f"/shops/{sid}/listings/{lid}/{kind}/{i}")
    if kind != "images":  # files and videos may be empty on a draft; and Etsy refuses a file identical to one still attached
        for i in old:
            drop(i)
        for up in uploads:
            up()
        return
    keeper = old[-1] if old else None
    for i in old[:-1]:
        drop(i)
    for up in uploads[:-1]:
        up()
    if keeper is not None:
        drop(keeper)
    if uploads:
        uploads[-1]()


def sync_draft(cl, shop_id: int, folder: Path, product) -> int:
    """Create the draft (first run) or update the same one, replace its media, never activate it. Returns the listing id."""
    folder = Path(folder)
    problems = preflight(folder)
    if problems:
        raise PublishError("; ".join(problems))
    seo = json.loads((folder / "seo.json").read_text())
    section = next(s["shop_section_id"] for s in cl.get(f"/shops/{shop_id}/sections")["results"] if s["title"] == product.SECTION)
    payload = listing_payload(product, seo, section)
    state_file = state_path(folder)
    if state_file.exists():
        lid = json.loads(state_file.read_text())["listing_id"]
        cl.patch(f"/shops/{shop_id}/listings/{lid}", data=payload)
    else:
        lid = cl.post(f"/shops/{shop_id}/listings", data=payload)["listing_id"]
        state_file.write_text(json.dumps({"listing_id": lid, "shop_id": shop_id}))  # saved before any upload, so a failed run is repairable
    set_price(cl, lid, product.PRICE_NZD_LIST)
    imgs, vids = media_set(folder)
    post = lambda kind, field, f, **kw: (lambda: cl.post(f"/shops/{shop_id}/listings/{lid}/{kind}", files=_part(f, field, **kw)))
    files = file_set(folder)
    plan = {"files": (files, [post("files", "file", f, name=f.name, rank=r) for r, f in enumerate(files, 1)]),
            "images": (imgs, [post("images", "image", f, rank=r) for r, f in enumerate(imgs, 1)]),
            "videos": (vids, [post("videos", "video", f, name=f.name) for f in vids])}
    hash_file = media_hash_path(folder)
    done = json.loads(hash_file.read_text()) if hash_file.exists() else {}
    for kind, (paths, uploads) in plan.items():
        now = [_sha(p) for p in paths]
        there = cl.get(LIST_PATH[kind].format(sid=shop_id, lid=lid))["results"]
        in_order = kind != "files" or [x.get("filename") for x in there] == [p.name for p in paths]  # buyer sees files in this order
        if done.get(kind) == now and len(there) == len(paths) and in_order:
            continue  # unchanged and already there: never re-upload (Etsy limits videos to 10 per listing per 24h)
        _replace(cl, shop_id, lid, kind, uploads)
        done[kind] = now
        hash_file.write_text(json.dumps(done))
    return lid


def _sha(path: Path) -> str:
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def media_hash_path(folder: Path) -> Path:
    return Path(folder).parent / f"{Path(folder).name}.media.json"


def set_price(cl, lid: int, price_nzd: float) -> None:
    """Etsy's updateListing ignores price; it lives in the listing inventory, so read it, change it, write it back."""
    inv = cl.get(f"/listings/{lid}/inventory")
    products = [{"sku": p.get("sku", ""), "property_values": p.get("property_values", []),
                 "offerings": [{"quantity": o["quantity"], "is_enabled": o["is_enabled"], "price": price_nzd} for o in p["offerings"]]}
                for p in inv["products"]]
    cl.put(f"/listings/{lid}/inventory", json={"products": products})


def _amount(price) -> float:
    return price["amount"] / price["divisor"] if isinstance(price, dict) else float(price)


def verify_draft(cl, shop_id: int, lid: int, folder: Path, product) -> list[str]:
    """Read the listing back from Etsy and compare with what we meant to send. Empty list = matches."""
    folder, probs = Path(folder), []
    seo = json.loads((folder / "seo.json").read_text())
    live = cl.get(f"/listings/{lid}")
    if live.get("state") != "draft":
        probs.append(f"state is {live.get('state')!r}, expected draft")
    if abs(_amount(live["price"]) - product.PRICE_NZD_LIST) > 0.005:
        probs.append(f"price is {_amount(live['price'])}, expected {product.PRICE_NZD_LIST}")
    if live.get("title") != seo["title"]:
        probs.append("title differs")
    got = {k: cl.get(LIST_PATH[k].format(sid=shop_id, lid=lid))["results"] for k in ID_KEY}
    imgs, vids = media_set(folder)
    want_files = [f.name for f in file_set(folder)]
    if len(got["images"]) != len(imgs):
        probs.append(f"{len(got['images'])} images on Etsy, expected {len(imgs)}")
    if len(got["videos"]) != len(vids):
        probs.append(f"{len(got['videos'])} videos on Etsy, expected {len(vids)}")
    if [x["filename"] for x in got["files"]] != want_files:
        probs.append(f"files out of order or wrong: {[x['filename'] for x in got['files']]} vs {want_files}")
    return probs


def approve(cl, shop_id: int, lid: int, folder: Path, product, *, developer_mode_off: bool, log: Path | None = None) -> None:
    """Make the draft public. Only after preflight and a clean read-back, and only when Developer Mode is off."""
    if not developer_mode_off:
        raise PublishError("Developer Mode must be off first (it hides listings from search)")
    live = cl.get(f"/listings/{lid}")
    if live.get("state") != "draft":
        raise PublishError(f"listing {lid} is {live.get('state')!r}, not a draft")
    problems = preflight(folder) + verify_draft(cl, shop_id, lid, folder, product)
    if problems:
        raise PublishError("; ".join(problems))
    cl.patch(f"/shops/{shop_id}/listings/{lid}", data={"state": "active"})
    if log:
        import datetime as dt
        Path(log).parent.mkdir(parents=True, exist_ok=True)
        with open(log, "a") as fh:
            fh.write(f"{dt.datetime.now().isoformat(timespec='seconds')} activated listing {lid} ({product.SLUG}) price NZ${product.PRICE_NZD_LIST}\n")
