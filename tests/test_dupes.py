import json

import pytest
from PIL import Image, ImageDraw

from intel import dupes
from intel.db import connect


def template(palette, layout="grid"):
    """Fake spreadsheet mockup: header bar + coloured cells. Same layout + new palette = reskin."""
    img = Image.new("RGB", (570, 456), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 570, 70], fill=palette[0])
    if layout == "grid":
        for r in range(6):
            for c in range(4):
                d.rectangle([20 + c * 135, 90 + r * 58, 140 + c * 135, 138 + r * 58], fill=palette[(r + c) % 3 + 1])
    else:
        d.ellipse([60, 100, 510, 440], fill=palette[1])
        d.rectangle([250, 80, 320, 450], fill=palette[2])
    return img


PINK = ["#d63384", "#f8d7e6", "#f1a7c8", "#fbe9f1"]
SAGE = ["#2f5d50", "#d8e6df", "#a3c4b5", "#eef4f1"]


def test_recoloured_image_clusters_with_original():
    a, a2, b = (dupes.hash_image(template(PINK)), dupes.hash_image(template(SAGE)),
                dupes.hash_image(template(PINK, layout="chart")))
    assert dupes.hamming(a, a2) <= dupes.PHASH_MAX
    assert dupes.hamming(a, b) > dupes.PHASH_MAX


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path / "t.db")
    c.execute("insert into shops values (1,'S','u',0)")
    c.execute("insert into runs(run_id, job, status) values (1,'snapshot','ok')")
    c.execute("insert into shop_snapshots values (1,'2026-11-22',0,0,0,0,1)")
    return c


def add(conn, lid, title, tags, img):
    conn.execute("insert into listings values (?,1,?,0,'u',?)", (lid, title, f"img{lid}"))
    conn.execute("insert into listing_snapshots (listing_id, snap_date, price_amount, currency, views, num_favorers, review_count, tags, run_id) values (?,'2026-11-22',1,'USD',0,0,0,?,1)", (lid, json.dumps(tags)))
    return img


def test_title_tag_rule_joins(conn):
    imgs = {1: add(conn, 1, "Annual Budget Spreadsheet Pink Google Sheets", ["budget", "annual budget", "excel"], template(PINK)),
            2: add(conn, 2, "Annual Budget Spreadsheet Sage Google Sheets", ["budget", "annual budget", "sheets"], template(PINK, "chart"))}
    cl = dupes.clusters(conn, 1, fetch=lambda url: imgs[int(url[3:])])
    assert sorted(map(sorted, cl)) == [[1, 2]]


def test_counts_unique_templates(conn):
    imgs = {1: add(conn, 1, "Budget Pink", ["a"], template(PINK)),
            2: add(conn, 2, "Budget Sage", ["b"], template(SAGE)),
            3: add(conn, 3, "Wedding Planner", ["c"], template(PINK, "chart"))}
    cl = dupes.clusters(conn, 1, fetch=lambda url: imgs[int(url[3:])])
    assert sorted(map(sorted, cl)) == [[1, 2], [3]]
    assert conn.execute("select count(*) from image_hashes").fetchone()[0] == 3


def test_broken_image_skipped_not_fatal(conn):
    imgs = {1: add(conn, 1, "Budget Pink", ["a"], template(PINK)), 2: add(conn, 2, "Other", ["b"], None)}

    def fetch(url):
        if imgs[int(url[3:])] is None:
            raise OSError("404")
        return imgs[int(url[3:])]

    assert sorted(map(sorted, dupes.clusters(conn, 1, fetch=fetch))) == [[1], [2]]


def test_same_brand_frame_different_products_not_merged(conn):
    """Live: shared mockup frame made budget + bookkeeping + Gantt look identical. Image match needs title overlap."""
    imgs = {1: add(conn, 1, "Budget Planner Excel Google Sheets", ["a"], template(PINK)),
            2: add(conn, 2, "Gantt Chart Project Timeline Tracker", ["b"], template(PINK))}
    cl = dupes.clusters(conn, 1, fetch=lambda url: imgs[int(url[3:])])
    assert sorted(map(sorted, cl)) == [[1], [2]]
