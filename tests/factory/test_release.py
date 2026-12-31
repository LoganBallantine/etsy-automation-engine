import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
import xlsxwriter

from factory import gauth, gsheet, release
from factory.verify import Feature


def tiny_xlsx(path, text="hello"):
    wb = xlsxwriter.Workbook(str(path))
    wb.add_worksheet("Setup").write("A1", text)
    wb.close()


STUB = SimpleNamespace(
    SLUG="stub-product", TITLE="Stub Product", STEPS=[("Setup", "Fill it in")],
    FIXTURE={}, expected=lambda f: {"left": ("Setup!A1", 5.0)})


@pytest.fixture
def env(tmp_path, monkeypatch):
    out_root = tmp_path / "products"
    seo = {"description": "A budget.", "status": "ok"}

    def fake_build(slug, theme_name="stone", out_root=out_root, assets=True):
        folder = out_root / slug
        (folder / "_work" / "renders").mkdir(parents=True, exist_ok=True)
        tiny_xlsx(folder / f"{slug}.xlsx")
        tiny_xlsx(folder / "_work" / f"{slug}-sample.xlsx")
        (folder / "_work" / "renders" / "setup.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (folder / "seo.json").write_text(json.dumps(seo))
        return {"slug": slug, "status": "draft", "stage": 1, "gate": {}, "files": {}, "seo_status": "ok"}

    monkeypatch.setattr(release.F, "build", fake_build)
    monkeypatch.setitem(release.REGISTRY, STUB.SLUG, STUB)
    drive = MagicMock()
    drive.files.return_value.create.return_value.execute.return_value = {"id": "SHEET1"}
    drive.files.return_value.update.return_value.execute.return_value = {"id": "SHEET1"}
    snaps = {"snap": gsheet.Snapshot(values={"Setup!A1": 5.0}, features=[])}
    monkeypatch.setattr(release.gsheet, "read_back", lambda sheets, sid, feats, cells=(): snaps["snap"])
    monkeypatch.setattr(release.review, "write", lambda *a, **k: None)
    return SimpleNamespace(drive=drive, sheets=MagicMock(), out_root=out_root, snaps=snaps, seo=seo, tmp=tmp_path)


def run(env):
    return release.run(STUB.SLUG, services=(env.drive, env.sheets), out_root=env.out_root)


def test_release_marks_release_ready_and_writes_links_and_two_pdfs(env):
    m = run(env)
    assert m["status"] == "release-ready" and m["stage"] == 2
    assert m["sheets_link"] == "https://docs.google.com/spreadsheets/d/SHEET1/copy"
    assert m["excel_link"] == "https://drive.google.com/uc?export=download&id=SHEET1"
    assert "guide_url" not in m
    folder = env.out_root / "stub-product"
    assert (folder / release.PDF_FILE).exists()  # one PDF: page 1 thanks and asks for a review, page 2 has the template buttons
    assert not (folder / "guide.pdf").exists()
    env.drive.permissions.return_value.create.assert_called()


def test_excel_file_is_uploaded_unconverted_and_shared(env):
    run(env)
    bodies = [c.kwargs["body"] for c in env.drive.files.return_value.create.call_args_list]
    assert {"name": "Stub Product.xlsx"} in bodies  # no Google mimeType: stays a plain .xlsx download
    assert env.drive.permissions.return_value.create.call_count == 2  # the Sheet and the Excel file


def test_rerun_reuses_both_file_ids(env):
    run(env)
    env.drive.files.return_value.create.reset_mock()
    run(env)
    updates = [c.kwargs["fileId"] for c in env.drive.files.return_value.update.call_args_list]
    assert updates == ["SHEET1", "SHEET1"]  # the Sheet and the Excel file are updated in place
    assert env.drive.files.return_value.create.call_count == 1  # only the throwaway gate copy


def test_placeholder_blocks_release(env):
    env.seo["description"] = "Your link: [GOOGLE SHEETS LINK – added at release]"
    m = run(env)
    assert m["status"] == "draft" and any("placeholder" in p for p in m["gate"]["sheets"]["problems"])


def test_gate_failure_keeps_status_draft_and_unshared(env):
    env.snaps["snap"] = gsheet.Snapshot(errors=["Bills!D6=#REF!"], values={"Setup!A1": 5.0})
    m = run(env)
    assert m["status"] == "draft" and not m["gate"]["sheets"]["ok"]
    env.drive.permissions.return_value.create.assert_not_called()


def test_login_required_leaves_draft_untouched(env, monkeypatch):
    def boom():
        raise gauth.LoginRequired("re-login")
    monkeypatch.setattr(release.gauth, "services", boom)
    monkeypatch.setattr(release.F, "build", lambda *a, **k: pytest.fail("build must not run"))
    with pytest.raises(gauth.LoginRequired):
        release.run(STUB.SLUG, out_root=env.out_root)


def test_product_workbook_has_no_placeholders_or_video_or_guide_lines(tmp_path):
    import openpyxl

    from factory.brand import load_theme
    from factory.products import paycheck_simple as mod
    mod.build(tmp_path / "x.xlsx", load_theme("stone"), None)
    text = " ".join(str(c.value) for ws in openpyxl.load_workbook(tmp_path / "x.xlsx") for row in ws.iter_rows() for c in row if c.value).lower()
    assert "[" not in text and "video guide" not in text and "stuck?" not in text and "netlify" not in text


def test_cli_release_runs_release(monkeypatch):
    from factory.__main__ import main
    got = []
    monkeypatch.setattr(release, "run", lambda slug, theme_name="stone", interaction=False: got.append(slug) or {"status": "release-ready"})
    assert main(["release", "paycheck-budget-simple"]) == 0 and got == ["paycheck-budget-simple"]


def test_interaction_video_records_on_a_throwaway_copy(env, monkeypatch):
    import subprocess
    env.drive.files.return_value.copy.return_value.execute.return_value = {"id": "COPY1"}
    seen = {}
    STUB.INTERACT = [("type", "Setup!A1", "x", "Type something")]

    def fake_record(url, actions, **kw):
        seen["url"] = url
        src = env.tmp / "raw.webm"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=gray:s=320x180:d=8", str(src)], check=True)
        return release.interact.Recording(src, 1.0)
    monkeypatch.setattr(release.interact, "record", fake_record)
    monkeypatch.setattr(release.gsheet, "sheet_today", lambda sheets, sid: __import__("datetime").date(2027, 3, 10))
    m = release.run(STUB.SLUG, services=(env.drive, env.sheets), out_root=env.out_root, interaction=True)
    assert (env.out_root / "stub-product" / "interaction.mp4").exists() and m["interaction_video"] == "interaction.mp4"
    assert "COPY1" in seen["url"] and "SHEET1" not in seen["url"]
    env.drive.files.return_value.delete.assert_any_call(fileId="COPY1")


def test_interaction_skipped_by_default(env):
    assert "interaction_video" not in run(env)


def test_release_polishes_charts_on_the_shipped_sheet_only(env, monkeypatch):
    calls = []
    monkeypatch.setattr(release.gsheet, "polish_charts", lambda sheets, sid: calls.append(sid))
    run(env)
    assert calls == ["SHEET1"]  # one call: the real Sheet, not the gate copy
