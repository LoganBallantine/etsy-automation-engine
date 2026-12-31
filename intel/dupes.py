"""Cluster listings that are the same base template (reskins/recolours) by image pHash or title+tag overlap."""
import io
import json
import re

import imagehash
import requests
from PIL import Image, ImageFilter, ImageOps

from intel import estimate as E

PHASH_MAX = 8
TITLE_MIN, TAG_MIN = 0.6, 0.5
IMG_TITLE_MIN = 0.3  # live: shops reuse one mockup frame across different products


def hash_image(img: Image.Image) -> str:
    # Greyscale + edges + autocontrast: layout survives a palette swap, colour doesn't matter.
    g = ImageOps.autocontrast(img.convert("L").filter(ImageFilter.FIND_EDGES))
    return str(imagehash.phash(g))


def hamming(a: str, b: str) -> int:
    return imagehash.hex_to_hash(a) - imagehash.hex_to_hash(b)


def _download(url: str) -> Image.Image:
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    return Image.open(io.BytesIO(r.content))


def _jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def _tokens(title: str) -> set:
    return set(re.findall(r"[a-z0-9]+", title.lower()))


def clusters(conn, shop_id, fetch=_download) -> list[list[int]]:
    last = E.ok_snapshots(conn, shop_id)[-1]["snap_date"]
    rows = conn.execute("SELECT l.listing_id, l.title, l.primary_image_url, ls.tags FROM listings l "
                        "JOIN listing_snapshots ls USING(listing_id) WHERE l.shop_id=? AND ls.snap_date=?",
                        (shop_id, last)).fetchall()
    hashes = {}
    for r in rows:
        cached = conn.execute("SELECT phash FROM image_hashes WHERE listing_id=?", (r["listing_id"],)).fetchone()
        if cached:
            hashes[r["listing_id"]] = cached[0]
        elif r["primary_image_url"]:
            try:
                h = hash_image(fetch(r["primary_image_url"]))
            except Exception:
                continue  # dead image link: fall back to title/tag rule for this listing
            conn.execute("INSERT OR REPLACE INTO image_hashes VALUES (?,?)", (r["listing_id"], h))
            hashes[r["listing_id"]] = h
    conn.commit()

    parent = {r["listing_id"]: r["listing_id"] for r in rows}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    info = [(r["listing_id"], _tokens(r["title"]), set(json.loads(r["tags"] or "[]"))) for r in rows]
    for i, (a, ta, ga) in enumerate(info):
        for b, tb, gb in info[i + 1:]:
            same_img = (a in hashes and b in hashes and hamming(hashes[a], hashes[b]) <= PHASH_MAX
                        and _jaccard(ta, tb) >= IMG_TITLE_MIN)
            same_text = _jaccard(ta, tb) >= TITLE_MIN and _jaccard(ga, gb) >= TAG_MIN
            if same_img or same_text:
                parent[find(a)] = find(b)
    groups: dict[int, list[int]] = {}
    for lid in parent:
        groups.setdefault(find(lid), []).append(lid)
    return sorted(groups.values(), key=len, reverse=True)
