from pathlib import Path
from unittest.mock import MagicMock

from factory import gsheet

SHEET_MIME = "application/vnd.google-apps.spreadsheet"


def fake_drive(new_id="NEWID"):
    drive = MagicMock()
    drive.files.return_value.create.return_value.execute.return_value = {"id": new_id}
    drive.files.return_value.update.return_value.execute.return_value = {"id": "OLDID"}
    return drive


def xlsx(tmp_path: Path) -> Path:
    p = tmp_path / "a.xlsx"
    p.write_bytes(b"PK\x03\x04")
    return p


def test_upload_converts_mime_type(tmp_path):
    drive = fake_drive()
    assert gsheet.upload(drive, xlsx(tmp_path), "Simple Paycheck Budget") == "NEWID"
    body = drive.files.return_value.create.call_args.kwargs["body"]
    assert body == {"name": "Simple Paycheck Budget", "mimeType": SHEET_MIME}


def test_upload_with_existing_id_updates_not_creates(tmp_path):
    drive = fake_drive()
    assert gsheet.upload(drive, xlsx(tmp_path), "x", existing_id="OLDID") == "OLDID"
    drive.files.return_value.create.assert_not_called()
    assert drive.files.return_value.update.call_args.kwargs["fileId"] == "OLDID"


def test_share_is_anyone_reader():
    drive = fake_drive()
    gsheet.share_view_only(drive, "ABC")
    kw = drive.permissions.return_value.create.call_args.kwargs
    assert kw["fileId"] == "ABC" and kw["body"] == {"type": "anyone", "role": "reader"}


def test_copy_link_format():
    assert gsheet.copy_link("ABC") == "https://docs.google.com/spreadsheets/d/ABC/copy"


def test_upload_file_keeps_xlsx_unconverted(tmp_path):
    drive = fake_drive()
    assert gsheet.upload_file(drive, xlsx(tmp_path), "Simple Paycheck Budget.xlsx") == "NEWID"
    assert drive.files.return_value.create.call_args.kwargs["body"] == {"name": "Simple Paycheck Budget.xlsx"}


def test_upload_file_with_existing_id_updates(tmp_path):
    drive = fake_drive()
    assert gsheet.upload_file(drive, xlsx(tmp_path), "x.xlsx", existing_id="OLDID") == "OLDID"
    drive.files.return_value.create.assert_not_called()


def test_download_link_format():
    assert gsheet.download_link("ABC") == "https://drive.google.com/uc?export=download&id=ABC"


def test_uploads_retry_transient_google_errors(tmp_path):
    drive = fake_drive()
    gsheet.upload(drive, xlsx(tmp_path), "n")
    gsheet.upload(drive, xlsx(tmp_path), "n", existing_id="OLDID")
    gsheet.upload_file(drive, xlsx(tmp_path), "n.xlsx")
    gsheet.upload_file(drive, xlsx(tmp_path), "n.xlsx", existing_id="OLDID")
    calls = drive.files.return_value.create.return_value.execute.call_args_list + drive.files.return_value.update.return_value.execute.call_args_list
    assert len(calls) == 4 and all(c.kwargs.get("num_retries") == 3 for c in calls)
