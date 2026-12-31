"""Drive/Sheets side of Stage 2: convert the built .xlsx to a Google Sheet, share it, build the buyer copy link."""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from googleapiclient.http import MediaFileUpload

from factory.verify import Feature

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
SHEET_MIME = "application/vnd.google-apps.spreadsheet"


def upload(drive, xlsx: Path, name: str, existing_id: str | None = None) -> str:
    """Convert xlsx to a Google Sheet. With existing_id the same file is updated, so the buyer link never changes."""
    media = MediaFileUpload(str(xlsx), mimetype=XLSX_MIME, resumable=False)
    if existing_id:
        return drive.files().update(fileId=existing_id, media_body=media, fields="id").execute(num_retries=3)["id"]
    return drive.files().create(body={"name": name, "mimeType": SHEET_MIME}, media_body=media, fields="id").execute(num_retries=3)["id"]


def upload_file(drive, path: Path, name: str, existing_id: str | None = None) -> str:
    """Upload the .xlsx as-is (no conversion) so buyers get a plain Excel download. Same id on re-run."""
    media = MediaFileUpload(str(path), mimetype=XLSX_MIME, resumable=False)
    if existing_id:
        return drive.files().update(fileId=existing_id, media_body=media, fields="id").execute(num_retries=3)["id"]
    return drive.files().create(body={"name": name}, media_body=media, fields="id").execute(num_retries=3)["id"]


def download_link(file_id: str) -> str:
    return f"https://drive.google.com/uc?export=download&id={file_id}"


def share_view_only(drive, sheet_id: str) -> None:
    drive.permissions().create(fileId=sheet_id, body={"type": "anyone", "role": "reader"}).execute()


def copy_link(sheet_id: str) -> str:
    return f"https://docs.google.com/spreadsheets/d/{sheet_id}/copy"


@dataclass
class Snapshot:
    errors: list[str] = field(default_factory=list)
    values: dict[str, Any] = field(default_factory=dict)
    features: list[Feature] = field(default_factory=list)


_FIELDS = ("sheets(properties(title),conditionalFormats(ranges),charts(position),"
           "data(startRow,startColumn,rowData(values(effectiveValue,dataValidation))))")


def _a1(col: int, row: int) -> str:
    from xlsxwriter.utility import xl_rowcol_to_cell
    return xl_rowcol_to_cell(row, col)


def _range_a1(r: dict) -> str:
    a = _a1(r.get("startColumnIndex", 0), r.get("startRowIndex", 0))
    b = _a1(r["endColumnIndex"] - 1, r["endRowIndex"] - 1)
    return a if a == b else f"{a}:{b}"


def _cells_of(rng: str) -> list[tuple[int, int]]:
    from xlsxwriter.utility import xl_cell_to_rowcol
    a, _, b = rng.partition(":")
    (r0, c0), (r1, c1) = xl_cell_to_rowcol(a), xl_cell_to_rowcol(b or a)
    return [(r, c) for r in range(r0, r1 + 1) for c in range(c0, c1 + 1)]


def read_back(sheets, sheet_id: str, features: list[Feature], cells=()) -> Snapshot:
    """Read the converted Sheet. Returns error cells, the values of `cells` ('Tab!A1'), and the expected `features` that are present."""
    resp = sheets.spreadsheets().get(spreadsheetId=sheet_id, fields=_FIELDS, includeGridData=True).execute()
    snap = Snapshot()
    want = {c.replace("$", "").replace("'", ""): c for c in cells}  # normalised ref -> ref as the caller wrote it
    for sh in resp.get("sheets", []):
        tab = sh["properties"]["title"]
        validated, present = set(), set()
        for g in sh.get("data", []):
            for dr, row in enumerate(g.get("rowData", [])):
                for dc, cell in enumerate(row.get("values", [])):
                    r, c = g.get("startRow", 0) + dr, g.get("startColumn", 0) + dc
                    if cell.get("dataValidation"):
                        validated.add((r, c))
                    ev = cell.get("effectiveValue", {})
                    if "errorValue" in ev:
                        snap.errors.append(f"{tab}!{_a1(c, r)}=#{ev['errorValue'].get('type', 'ERROR')}!")
                    ref = f"{tab}!{_a1(c, r)}"
                    if ref in want:
                        snap.values[want[ref]] = ev.get("numberValue", ev.get("stringValue", ev.get("boolValue")))
        for cf in sh.get("conditionalFormats", []):
            present |= {Feature(tab, "cond_format", _range_a1(r)) for r in cf.get("ranges", [])}
        for ch in sh.get("charts", []):
            a = ch["position"]["overlayPosition"]["anchorCell"]
            present.add(Feature(tab, "chart", _a1(a.get("columnIndex", 0), a.get("rowIndex", 0))))
        present |= {f for f in features if f.tab == tab and f.kind == "validation" and set(_cells_of(f.key)) <= validated}
        snap.features += [f for f in features if f.tab == tab and f in present]
    return snap


def sheet_today(sheets, sheet_id: str):
    """The date Google's TODAY() gives this spreadsheet (its timezone can differ from this machine's). Writes a scratch cell: use on a copy."""
    import datetime as dt
    ref = "Start Here!Z1"
    sheets.spreadsheets().values().update(spreadsheetId=sheet_id, range=ref, valueInputOption="USER_ENTERED",
                                          body={"values": [['=TEXT(TODAY(),"yyyy-mm-dd")']]}).execute()
    got = sheets.spreadsheets().values().get(spreadsheetId=sheet_id, range=ref).execute()["values"][0][0]
    return dt.date.fromisoformat(got)


WHITE = {"red": 1, "green": 1, "blue": 1}


def polish_charts(sheets, sheet_id: str) -> None:
    """Remove the grey frame Google puts around every converted chart (the Excel design has none)."""
    resp = sheets.spreadsheets().get(spreadsheetId=sheet_id, fields="sheets(charts(chartId))").execute()
    reqs = [{"updateEmbeddedObjectBorder": {"objectId": ch["chartId"], "fields": "color,colorStyle",
                                             "border": {"color": WHITE, "colorStyle": {"rgbColor": WHITE}}}}
            for sh in resp.get("sheets", []) for ch in sh.get("charts", [])]
    if reqs:
        sheets.spreadsheets().batchUpdate(spreadsheetId=sheet_id, body={"requests": reqs}).execute(num_retries=3)
