import openpyxl
import pytest

from factory import blocks
from factory.brand import load_theme


@pytest.fixture
def built(tmp_path):
    p = tmp_path / "b.xlsx"
    with blocks.Book(p, load_theme("stone")) as book:
        ws = book.sheet("Dashboard")
        blocks.title_band(book, ws, "Simple Paycheck Budget", "Know what's left every payday")
        blocks.kpi_card(book, ws, 5, 1, "Left to spend", "=1000-250")
        blocks.table(book, ws, 9, 1, ["Name", "Amount"], [20, 12], rows=5)
        blocks.dropdown(book, ws, "B10:B14", ["Weekly", "Biweekly"])
        blocks.label(book, ws, "A20", "Works in Excel and Google Sheets")
        blocks.formula(book, ws, "C20", blocks.bar("C5", "C6"))
    return p, book


def test_fonts_only_georgia_calibri(built):
    p, _ = built
    wb = openpyxl.load_workbook(p)
    names = {c.font.name for ws in wb for row in ws.iter_rows() for c in row if c.value is not None}
    assert names and names <= {"Georgia", "Calibri"}


def test_formulas_recorded(built):
    _, book = built
    assert "=1000-250" in book.formulas and any(f.startswith("=IFERROR(REPT(") for f in book.formulas)
    assert "Works in Excel and Google Sheets" in book.labels and "Simple Paycheck Budget" in book.labels


def test_dropdown_validation_present(built):
    p, _ = built
    ws = openpyxl.load_workbook(p)["Dashboard"]
    dv = ws.data_validations.dataValidation
    assert any("B10:B14" in str(d.sqref) and '"Weekly,Biweekly"' in d.formula1 for d in dv)


def test_bar_formula_text():
    assert blocks.bar("C5", "C6", width=10) == '=IFERROR(REPT("█",ROUND(C5/C6*10,0))&REPT("░",10-ROUND(C5/C6*10,0)),"")'


def test_gridlines_hidden(built):
    p, _ = built
    ws = openpyxl.load_workbook(p)["Dashboard"]
    assert ws.sheet_view.showGridLines is False


def _strings(path):
    return " | ".join(str(c.value) for ws in openpyxl.load_workbook(path) for row in ws.iter_rows() for c in row if isinstance(c.value, str))


def test_start_here_block_has_steps_legend_and_faq(tmp_path):
    p = tmp_path / "s.xlsx"
    with blocks.Book(p, load_theme("stone")) as book:
        ws = book.sheet("Start Here")
        blocks.start_here(book, ws, welcome=("Welcome", "Two tabs to fill in"),
                          steps=[("Setup", "Tell it how you're paid"), ("Bills", "Add each bill"),
                                 ("Dashboard", "See what's left"), ("Make it yours", "Pick a theme")],
                          you_type=["Setup", "Bills"], automated=["Paychecks", "Dashboard"],
                          ticks=("Tick Paid on Bills", ["Still to pay drops", "Dashboard updates"]),
                          faq=[("Q1?", "A1."), ("Q2?", "A2."), ("Q3?", "A3."), ("Q4?", "A4."), ("Q5?", "A5.")],
                          footer=["Video guide: https://example.com/g/"])
    t = _strings(p)
    for want in ("Welcome", "STEP 1", "STEP 4", "Make it yours", "YOU TYPE", "AUTOMATIC", "Paychecks", "TICK PAID ON BILLS",
                 "Q5?", "A5.", "https://example.com/g/"):
        assert want.upper() in t.upper(), want


def test_start_here_block_uses_only_theme_fonts(tmp_path):
    p = tmp_path / "s.xlsx"
    with blocks.Book(p, load_theme("stone")) as book:
        blocks.start_here(book, book.sheet("Start Here"), welcome=("W", "s"), steps=[("A", "a")] * 4, you_type=["x"],
                          automated=["y"], ticks=("T", ["z"]), faq=[("Q?", "A.")], footer=["f"])
    names = {c.font.name for ws in openpyxl.load_workbook(p) for row in ws.iter_rows() for c in row if c.value is not None}
    assert names <= {"Georgia", "Calibri"}


def test_table_body_is_white_with_a_light_grid_and_no_banding(built):
    p, _ = built
    ws = openpyxl.load_workbook(p)["Dashboard"]
    for ref in ("B11", "C11", "B12", "C12", "B13", "C14"):  # table header at row 10, body below: no alternating fill
        c = ws[ref]
        assert c.fill.fgColor.rgb == "FFFFFFFF", ref
        for side in (c.border.left, c.border.right, c.border.top, c.border.bottom):
            assert side.style == "thin" and side.color.rgb == "FFCCCCCC", ref


def test_table_cells_are_centered_by_default(built):
    p, _ = built
    ws = openpyxl.load_workbook(p)["Dashboard"]
    for ref in ("B11", "C12", "B13"):
        assert ws[ref].alignment.horizontal == "center", ref


def test_title_band_is_merged_and_centered_over_its_width(built):
    p, _ = built
    ws = openpyxl.load_workbook(p)["Dashboard"]
    merged = {str(r): r for r in ws.merged_cells.ranges}
    assert "B2:K2" in merged and "B3:K3" in merged
    assert ws["B2"].alignment.horizontal == "center" and ws["B3"].alignment.horizontal == "center"
