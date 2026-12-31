import json
from types import SimpleNamespace

import pytest

from factory import publish

PRODUCT = SimpleNamespace(SLUG="stub", TITLE="Stub", PRICE_NZD_LIST=40.60, SECTION="Budget Planners", TAXONOMY_ID=12487)
TAGS = [f"tag number {i}" for i in range(13)]


def make_folder(tmp_path, **over):
    f = tmp_path / "stub"
    (f / "images").mkdir(parents=True)
    for i in range(20):
        (f / "images" / f"{i + 1:02d}-x.jpg").write_bytes(b"jpg")
    for n in ("interaction.mp4", "listing.mp4", "tour.mp4", publish.PDF_FILE, "stub.xlsx", "bonus-payday-reset-checklist.pdf"):
        (f / n).write_bytes(b"x")
    (f / "manifest.json").write_text(json.dumps({"status": "release-ready", "stage": 2}))
    (f / "seo.json").write_text(json.dumps({"title": "A title", "description": "A description.", "tags": TAGS}))
    for k, v in over.items():
        (f / k).write_text(v) if isinstance(v, str) else None
    return f


def test_preflight_passes_a_complete_release_ready_folder(tmp_path):
    assert publish.preflight(make_folder(tmp_path)) == []


def test_preflight_refuses_a_draft_status(tmp_path):
    f = make_folder(tmp_path)
    (f / "manifest.json").write_text(json.dumps({"status": "draft", "stage": 1}))
    assert any("release-ready" in p for p in publish.preflight(f))


def test_preflight_refuses_wrong_image_and_video_counts(tmp_path):
    f = make_folder(tmp_path)
    (f / "images" / "20-x.jpg").unlink()
    (f / "listing.mp4").unlink()
    probs = " ".join(publish.preflight(f))
    assert "20 images" in probs and "2 videos" in probs


def test_preflight_refuses_placeholders_long_title_and_bad_tags(tmp_path):
    f = make_folder(tmp_path)
    (f / "seo.json").write_text(json.dumps({"title": "x" * 141, "description": "see [GOOGLE SHEETS LINK]", "tags": TAGS[:12] + ["y" * 21]}))
    probs = " ".join(publish.preflight(f))
    assert "title" in probs and "placeholder" in probs and "tag" in probs


def test_file_set_order_is_the_one_pdf_then_xlsx_then_bonus(tmp_path):
    names = [p.name for p in publish.file_set(make_folder(tmp_path))]
    assert names == [publish.PDF_FILE, "stub.xlsx", "bonus-payday-reset-checklist.pdf"]


def test_file_set_refuses_a_file_over_20mb(tmp_path):
    f = make_folder(tmp_path)
    (f / "stub.xlsx").write_bytes(b"0" * (publish.MAX_FILE + 1))
    assert any("20 MB" in p for p in publish.preflight(f))


def test_media_set_orders_interaction_video_first_and_drops_tour(tmp_path):
    imgs, vids = publish.media_set(make_folder(tmp_path))
    assert len(imgs) == 20 and imgs == sorted(imgs)
    assert [v.name for v in vids] == ["interaction.mp4", "listing.mp4"]


def test_payload_has_nzd_price_download_type_and_joined_tags():
    seo = {"title": "T", "description": "D", "tags": TAGS}
    p = publish.listing_payload(PRODUCT, seo, 99)
    assert p["price"] == 40.60 and p["type"] == "download" and p["shop_section_id"] == 99 and p["taxonomy_id"] == 12487
    assert p["tags"] == ",".join(TAGS) and p["who_made"] == "i_did"


class FakeEtsy:
    """Minimal Etsy: remembers a listing's images/files/videos so we can see what a sync leaves behind."""

    def __init__(self, existing=None, fail_on=None):
        self.calls, self.fail_on, self.n = [], fail_on, 0
        self.listing = dict(existing or {})
        self.media = {"images": [], "files": [], "videos": []}

    def _id(self):
        self.n += 1
        return 1000 + self.n

    def get(self, path, **params):
        self.calls.append(("GET", path))
        if path.endswith("/inventory"):
            p = self.listing.get("price", 24.99)
            amt = p if isinstance(p, dict) else {"amount": round(p * 100), "divisor": 100, "currency_code": "NZD"}
            return {"products": [{"sku": "", "property_values": [], "offerings": [{"price": amt, "quantity": 999, "is_enabled": True}]}]}
        if path.endswith("/sections"):
            return {"results": [{"title": "Budget Planners", "shop_section_id": 7}]}
        kind = next((k for k in ("images", "files", "videos") if path.endswith("/" + k)), None)
        if kind:
            return {"results": [{publish.ID_KEY[kind]: i, "filename": n, "rank": r} for r, (i, n) in enumerate(self.media[kind], 1)]}
        return self.listing

    def post(self, path, data=None, files=None, **kw):
        self.calls.append(("POST", path))
        if path.endswith("/listings"):
            self.listing = {"listing_id": 555, "state": "draft", **data}
            return {"listing_id": 555}
        kind = next(k for k in ("images", "files", "videos") if path.endswith("/" + k))
        if len(self.media[kind]) >= {"images": 20, "files": 5, "videos": 2}[kind]:  # Etsy's caps
            raise RuntimeError(f"too many {kind}")
        name = next(iter(files.values()))[0]
        if kind == "files" and name in [n for _, n in self.media["files"]]:  # Etsy refuses a file identical to one already attached
            raise RuntimeError(f"File {name} is already attached to this listing.")
        if self.fail_on == name:
            raise RuntimeError("boom")
        item = (self._id(), name)
        if kind == "files":  # Etsy puts a file with no rank first; an explicit rank puts it at that position
            rank = int(files["rank"][1]) if "rank" in files else 0
            self.ranks = getattr(self, "ranks", {}) | {item[0]: rank}
            self.media[kind].append(item)
            rk = lambda m: self.ranks.get(m[0], 99)  # items planted by a test have no rank
            self.media[kind].sort(key=lambda m: (rk(m), -m[0] if rk(m) == 0 else m[0]))
        else:
            self.media[kind].append(item)
        return {}

    def patch(self, path, data=None, **kw):
        self.calls.append(("PATCH", path))
        self.listing.update({k: v for k, v in (data or {}).items() if k != "price"})  # Etsy's updateListing ignores price
        return {}

    def put(self, path, json=None, **kw):
        self.calls.append(("PUT", path))
        self.listing["price"] = {"amount": round(json["products"][0]["offerings"][0]["price"] * 100), "divisor": 100, "currency_code": "NZD"}
        return {}

    def delete(self, path, **kw):
        self.calls.append(("DELETE", path))
        kind = next(k for k in ("images", "files", "videos") if f"/{k}/" in path)
        gone = int(path.rsplit("/", 1)[1])
        if kind == "images" and len(self.media["images"]) <= 1:  # Etsy: a listing must keep at least one image
            raise RuntimeError("Listings must have at least 1 image")
        self.media[kind] = [m for m in self.media[kind] if m[0] != gone]
        return {}


def names(client, kind):
    return [n for _, n in client.media[kind]]


def test_first_run_creates_one_draft_and_stores_the_id(tmp_path):
    f, c = make_folder(tmp_path), FakeEtsy()
    assert publish.sync_draft(c, 1, f, PRODUCT) == 555
    assert json.loads((f.parent / "stub.etsy.json").read_text()) == {"listing_id": 555, "shop_id": 1}
    assert [x for x in c.calls if x == ("POST", "/shops/1/listings")] == [("POST", "/shops/1/listings")]
    assert c.listing["state"] == "draft"
    assert len(c.media["images"]) == 20 and len(c.media["files"]) == 3 and names(c, "videos") == ["interaction.mp4", "listing.mp4"]
    assert names(c, "files")[0] == publish.PDF_FILE


def test_second_run_updates_the_same_listing_and_creates_nothing(tmp_path):
    f, c = make_folder(tmp_path), FakeEtsy()
    publish.sync_draft(c, 1, f, PRODUCT)
    c.calls.clear()
    assert publish.sync_draft(c, 1, f, PRODUCT) == 555
    assert ("POST", "/shops/1/listings") not in c.calls and ("PATCH", "/shops/1/listings/555") in c.calls
    assert len(c.media["images"]) == 20 and len(c.media["files"]) == 3  # replaced, not doubled


def test_stale_media_from_an_older_build_is_removed(tmp_path):
    f, c = make_folder(tmp_path), FakeEtsy()
    publish.sync_draft(c, 1, f, PRODUCT)
    c.media["files"] += [(9001, "guide.pdf")]; c.media["videos"] += [(9002, "tutorial.mp4")]
    publish.sync_draft(c, 1, f, PRODUCT)
    assert "guide.pdf" not in names(c, "files") and "tutorial.mp4" not in names(c, "videos")


def test_a_failed_upload_keeps_the_listing_id_so_a_rerun_repairs_the_same_draft(tmp_path):
    f = make_folder(tmp_path)
    c = FakeEtsy(fail_on="listing.mp4")
    with pytest.raises(RuntimeError):
        publish.sync_draft(c, 1, f, PRODUCT)
    assert json.loads((f.parent / "stub.etsy.json").read_text())["listing_id"] == 555
    c.fail_on = None
    publish.sync_draft(c, 1, f, PRODUCT)
    assert names(c, "videos") == ["interaction.mp4", "listing.mp4"] and len(c.media["images"]) == 20


def test_sync_refuses_a_folder_that_fails_preflight_and_makes_no_calls(tmp_path):
    f, c = make_folder(tmp_path), FakeEtsy()
    (f / "manifest.json").write_text(json.dumps({"status": "draft", "stage": 1}))
    with pytest.raises(publish.PublishError):
        publish.sync_draft(c, 1, f, PRODUCT)
    assert c.calls == []


def test_verify_reports_wrong_counts_wrong_order_and_wrong_price(tmp_path):
    f, c = make_folder(tmp_path), FakeEtsy()
    publish.sync_draft(c, 1, f, PRODUCT)
    assert publish.verify_draft(c, 1, 555, f, PRODUCT) == []
    c.media["files"].reverse(); c.media["images"].pop(); c.listing["price"] = {"amount": 2499, "divisor": 100, "currency_code": "NZD"}
    probs = " ".join(publish.verify_draft(c, 1, 555, f, PRODUCT))
    assert "files out of order" in probs and "19 images" in probs and "price" in probs


def test_approve_refuses_without_developer_mode_off(tmp_path):
    f, c = make_folder(tmp_path), FakeEtsy()
    publish.sync_draft(c, 1, f, PRODUCT)
    with pytest.raises(publish.PublishError, match="Developer Mode"):
        publish.approve(c, 1, 555, f, PRODUCT, developer_mode_off=False)
    assert c.listing["state"] == "draft"


def test_approve_refuses_a_listing_that_is_not_a_draft_or_does_not_verify(tmp_path):
    f, c = make_folder(tmp_path), FakeEtsy()
    publish.sync_draft(c, 1, f, PRODUCT)
    c.media["images"].pop()
    with pytest.raises(publish.PublishError, match="images"):
        publish.approve(c, 1, 555, f, PRODUCT, developer_mode_off=True)
    c.listing["state"] = "active"
    with pytest.raises(publish.PublishError, match="draft"):
        publish.approve(c, 1, 555, f, PRODUCT, developer_mode_off=True)


def test_approve_sets_state_active_and_logs(tmp_path):
    f, c = make_folder(tmp_path), FakeEtsy()
    publish.sync_draft(c, 1, f, PRODUCT)
    log = tmp_path / "publish.log"
    publish.approve(c, 1, 555, f, PRODUCT, developer_mode_off=True, log=log)
    assert c.listing["state"] == "active" and "555" in log.read_text()


def test_cli_publish_is_a_dry_run_unless_apply_is_given(monkeypatch, capsys):
    from factory.__main__ import main
    monkeypatch.setattr(publish, "client", lambda: pytest.fail("dry run must not touch Etsy"))
    rc = main(["publish", "paycheck-budget-simple"])
    out = capsys.readouterr().out
    assert rc in (0, 1) and "DRY RUN" in out and "thank-you-and-your-templates.pdf" in out


def test_cli_publish_apply_calls_sync_draft_and_verify_once(monkeypatch, capsys):
    from factory.__main__ import main
    calls = []
    monkeypatch.setattr(publish, "client", lambda: SimpleNamespace(get=lambda p, **k: {"shop_id": 1}))
    monkeypatch.setattr(publish, "sync_draft", lambda cl, sid, folder, product: calls.append("sync") or 555)
    monkeypatch.setattr(publish, "verify_draft", lambda *a: calls.append("verify") or [])
    monkeypatch.setattr(publish, "preflight", lambda folder: [])
    assert main(["publish", "paycheck-budget-simple", "--apply"]) == 0 and calls == ["sync", "verify"]
    assert "555" in capsys.readouterr().out


def test_cli_approve_needs_both_flags(monkeypatch):
    from factory.__main__ import main
    with pytest.raises(SystemExit):
        main(["approve", "paycheck-budget-simple", "--yes-publish"])


def test_the_listing_id_survives_a_rebuild_that_deletes_the_product_folder(tmp_path):
    import shutil
    f, c = make_folder(tmp_path), FakeEtsy()
    publish.sync_draft(c, 1, f, PRODUCT)
    shutil.rmtree(f)  # `factory build` / `factory release` wipe the folder every run
    f = make_folder(tmp_path)
    c.calls.clear()
    assert publish.sync_draft(c, 1, f, PRODUCT) == 555
    assert ("POST", "/shops/1/listings") not in c.calls  # updated in place, no second listing


def test_replacing_a_full_set_of_media_respects_etsys_caps_and_the_one_image_minimum(tmp_path):
    f, c = make_folder(tmp_path), FakeEtsy()
    publish.sync_draft(c, 1, f, PRODUCT)          # now holds 20 images, 4 files, 2 videos: every cap is already reached
    publish.sync_draft(c, 1, f, PRODUCT)          # must swap everything without ever exceeding a cap or hitting zero images
    assert len(c.media["images"]) == 20 and len(c.media["files"]) == 3 and len(c.media["videos"]) == 2
    assert names(c, "files")[0] == publish.PDF_FILE


def test_a_draft_that_holds_a_single_old_image_is_replaced_cleanly(tmp_path):
    f, c = make_folder(tmp_path), FakeEtsy()
    publish.sync_draft(c, 1, f, PRODUCT)
    c.media = {"images": [(7001, "old-hero.jpg")], "files": [(7002, "guide.pdf")], "videos": []}
    publish.sync_draft(c, 1, f, PRODUCT)
    assert "old-hero.jpg" not in names(c, "images") and len(c.media["images"]) == 20 and names(c, "files")[0] == publish.PDF_FILE


def test_price_changes_go_through_the_inventory_endpoint(tmp_path):
    f, c = make_folder(tmp_path), FakeEtsy()
    publish.sync_draft(c, 1, f, PRODUCT)
    c.listing["price"] = {"amount": 2499, "divisor": 100, "currency_code": "NZD"}  # an old price is on the draft
    publish.sync_draft(c, 1, f, PRODUCT)
    assert ("PUT", "/listings/555/inventory") in c.calls
    assert publish.verify_draft(c, 1, 555, f, PRODUCT) == []


def test_files_keep_the_buyer_order_even_though_etsy_lists_newest_first(tmp_path):
    f, c = make_folder(tmp_path), FakeEtsy()
    publish.sync_draft(c, 1, f, PRODUCT)
    assert names(c, "files") == [publish.PDF_FILE, "stub.xlsx", "bonus-payday-reset-checklist.pdf"]


def test_replacing_files_when_etsy_lists_the_old_ones_newest_first(tmp_path):
    """Real draft state: identical files already attached, listed newest first. Swapping must not hit 'already attached'."""
    f, c = make_folder(tmp_path), FakeEtsy()
    publish.sync_draft(c, 1, f, PRODUCT)
    c.media["files"] = [(9003, "bonus-payday-reset-checklist.pdf"), (9002, "stub.xlsx"), (9001, publish.PDF_FILE)]
    c.ranks = {}
    publish.sync_draft(c, 1, f, PRODUCT)
    assert names(c, "files") == [publish.PDF_FILE, "stub.xlsx", "bonus-payday-reset-checklist.pdf"]


def test_unchanged_media_is_not_reuploaded_but_changed_media_is(tmp_path):
    f, c = make_folder(tmp_path), FakeEtsy()
    publish.sync_draft(c, 1, f, PRODUCT)
    c.calls.clear()
    publish.sync_draft(c, 1, f, PRODUCT)
    assert not [x for x in c.calls if x[0] in ("POST", "DELETE") and "/listings/555/" in x[1]], "nothing changed, nothing re-uploaded"
    (f / "listing.mp4").write_bytes(b"new video")
    c.calls.clear()
    publish.sync_draft(c, 1, f, PRODUCT)
    posts = [x[1] for x in c.calls if x[0] == "POST"]
    assert posts and all(p.endswith("/videos") for p in posts) and names(c, "videos") == ["interaction.mp4", "listing.mp4"]
