import xlsxwriter

from factory import gsheet, verify
from factory.verify import Feature


def tiny(path):
    wb = xlsxwriter.Workbook(str(path))
    ws = wb.add_worksheet("Setup")
    ws.write("A1", 1)
    ws.data_validation("C5", {"validate": "list", "source": ["a", "b"]})
    ws.conditional_format("B1:C3", {"type": "formula", "criteria": "=TRUE", "format": wb.add_format({"bg_color": "#FF0000"})})
    ch = wb.add_chart({"type": "column"})
    ch.add_series({"values": "=Setup!$A$1:$A$1"})
    ws.insert_chart("H11", ch)
    wb.add_worksheet("_calc").hide()
    wb.close()
    return path


def test_xlsx_features_lists_all_three_kinds(tmp_path):
    got = set(verify.xlsx_features(tiny(tmp_path / "t.xlsx")))
    assert got == {Feature("Setup", "validation", "C5"), Feature("Setup", "cond_format", "B1:C3"),
                   Feature("Setup", "chart", "H11")}


def snap(**kw):
    base = dict(errors=[], values={"Dashboard!B6": 872.0}, features=[Feature("Setup", "validation", "C5")])
    return gsheet.Snapshot(**{**base, **kw})


EXPECTED = {"left": ("Dashboard!B6", 872.0)}
FEATS = [Feature("Setup", "validation", "C5")]


def test_gate_passes_when_values_and_features_match():
    assert verify.sheets_gate(snap(), EXPECTED, FEATS).ok


def test_gate_fails_on_error_cell():
    r = verify.sheets_gate(snap(errors=["Bills!D6=#REF!"]), EXPECTED, FEATS)
    assert not r.ok and any("#REF!" in p for p in r.problems)


def test_gate_reports_missing_cond_format_by_tab_and_range():
    feats = FEATS + [Feature("Setup", "cond_format", "B1:K3")]
    r = verify.sheets_gate(snap(), EXPECTED, feats)
    assert not r.ok and "missing cond_format Setup!B1:K3" in r.problems


def test_gate_value_mismatch_names_cell():
    r = verify.sheets_gate(snap(values={"Dashboard!B6": 800.0}), EXPECTED, FEATS)
    assert not r.ok and any("Dashboard!B6" in p and "872" in p for p in r.problems)


def _grid(rows, start_row=0, start_col=0):
    return {"startRow": start_row, "startColumn": start_col, "rowData": [{"values": r} for r in rows]}


class FakeSheets:
    def __init__(self, payload):
        self.payload = payload

    def spreadsheets(self):
        return self

    def get(self, spreadsheetId, fields, includeGridData=True):
        self.fields = fields
        return self

    def execute(self, **kw):
        return self.payload


PAYLOAD = {"sheets": [{
    "properties": {"title": "Setup"},
    "conditionalFormats": [{"ranges": [{"startRowIndex": 0, "endRowIndex": 3, "startColumnIndex": 1, "endColumnIndex": 11}]}],
    "charts": [{"position": {"overlayPosition": {"anchorCell": {"rowIndex": 10, "columnIndex": 7}}}}],
    "data": [_grid([[{"effectiveValue": {"numberValue": 872.0}}, {"effectiveValue": {"errorValue": {"type": "REF", "message": "x"}}}],
                    [{"dataValidation": {"condition": {"type": "ONE_OF_LIST"}}}, {}]])],
}]}


def test_read_back_maps_features_values_and_errors():
    feats = [Feature("Setup", "cond_format", "B1:K3"), Feature("Setup", "chart", "H11"),
             Feature("Setup", "validation", "A2"), Feature("Setup", "validation", "A1:A2")]
    s = gsheet.read_back(FakeSheets(PAYLOAD), "id", feats, cells=["Setup!A1"])
    assert Feature("Setup", "cond_format", "B1:K3") in s.features
    assert Feature("Setup", "chart", "H11") in s.features
    assert Feature("Setup", "validation", "A2") in s.features
    assert Feature("Setup", "validation", "A1:A2") not in s.features  # A1 has no validation
    assert s.values == {"Setup!A1": 872.0}
    assert s.errors == ["Setup!B1=#REF!"]


def test_sheets_gate_compares_dates_by_serial():
    import datetime as dt
    serial = (dt.date(2025, 1, 1) - dt.date(1899, 12, 30)).days
    r = verify.sheets_gate(snap(values={"Setup!C7": float(serial)}), {"d": ("Setup!C7", dt.date(2025, 1, 1))}, [])
    assert r.ok, r.problems


def test_read_back_matches_refs_with_dollar_signs_and_quotes():
    s = gsheet.read_back(FakeSheets(PAYLOAD), "id", [], cells=["'Setup'!$A$1"])
    assert s.values == {"'Setup'!$A$1": 872.0}


class RecordingSheets(FakeSheets):
    def __init__(self, payload):
        super().__init__(payload)
        self.requests = []

    def batchUpdate(self, spreadsheetId, body):
        self.requests += body["requests"]
        return self


CHART_PAYLOAD = {"sheets": [{"properties": {"title": "Dashboard"}, "charts": [
    {"chartId": 11, "position": {"overlayPosition": {"anchorCell": {"rowIndex": 10, "columnIndex": 7}}},
     "spec": {"basicChart": {"axis": [{"position": "BOTTOM_AXIS"}, {"position": "LEFT_AXIS"}]}}},
    {"chartId": 22, "position": {"overlayPosition": {"anchorCell": {"rowIndex": 10, "columnIndex": 1}}},
     "spec": {"pieChart": {}}}]}]}


def test_polish_charts_removes_every_chart_border():
    rs = RecordingSheets(CHART_PAYLOAD)
    gsheet.polish_charts(rs, "id")
    borders = [r["updateEmbeddedObjectBorder"]["objectId"] for r in rs.requests if "updateEmbeddedObjectBorder" in r]
    assert sorted(borders) == [11, 22] and not any("updateChartSpec" in r for r in rs.requests)
