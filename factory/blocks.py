"""Reusable sheet blocks over xlsxwriter. Every formula and label written is recorded for the lints."""
from pathlib import Path

import xlsxwriter
from xlsxwriter.utility import xl_rowcol_to_cell

from factory.brand import FONTS, PALETTES, Theme

HEAD, BODY = FONTS["excel"]
GRID = "#CCCCCC"  # light grid between table cells


def _cell(ref: str) -> tuple[int, int]:
    from xlsxwriter.utility import xl_cell_to_rowcol
    return xl_cell_to_rowcol(ref.replace("$", ""))


class Book:
    def __init__(self, path: Path, theme: Theme, render: bool = False, highlight: tuple[str, str | list[str]] | None = None):
        self.path, self.theme, self.render, self.highlight = Path(path), theme, render, highlight
        self.formulas: list[str] = []
        self.by_sheet: dict[str, list[str]] = {}
        self.roles: list[tuple[str, str, str]] = []  # (sheet, range, role) recolored by the theme picker
        self.theme_cell: str | None = None  # e.g. 'Setup!$C$13' enables the picker
        self.labels: list[str] = []
        self._fmt: dict[tuple, object] = {}
        self.wb = xlsxwriter.Workbook(str(self.path))
        self.wb.formats[0].set_font_name(BODY)  # default cell font: Calibri

    def __enter__(self):
        return self

    def _theme_rules(self):
        """One conditional format per palette per themed range, keyed on the theme dropdown (INDIRECT for Sheets)."""
        looks = {"band": lambda p: {"bg_color": p["bg"]}, "card": lambda p: {"bg_color": p["soft"]},
                 "hero": lambda p: {"bg_color": p["accent"], "font_color": "#FFFFFF"},
                 "header": lambda p: {"bg_color": p["accent"], "font_color": "#FFFFFF"},
                 "accent_text": lambda p: {"font_color": p["accent"]}}
        fmts = {}
        for name, pal in PALETTES.items():
            if name == "Stone":
                continue
            crit = f'=INDIRECT("{self.theme_cell}")="{name}"'
            for sheet, rng, role in self.roles:
                key = (name, role)
                if key not in fmts:
                    fmts[key] = self.wb.add_format(looks[role](pal))
                self.wb.get_worksheet_by_name(sheet).conditional_format(rng, {"type": "formula", "criteria": crit, "format": fmts[key]})
                self.formulas.append(crit)

    def __exit__(self, *exc):
        if self.theme_cell:
            self._theme_rules()
        if self.highlight:  # tutorial frames: outline the exact cells being explained (overlay, cells untouched)
            tab, rngs = self.highlight
            from xlsxwriter.utility import xl_rowcol_to_cell
            ws = self.wb.get_worksheet_by_name(tab)
            for rng in ([rngs] if isinstance(rngs, str) else rngs):
                a, b = (rng.split(":") + [rng])[:2]
                (r0, c0), (r1, c1) = (_cell(a), _cell(b))
                for r in range(r0, r1 + 1):  # outer edge only, one rule per edge cell (LibreOffice applies one rule per cell)
                    for c in range(c0, c1 + 1):
                        edges = {k: 2 for k, on in (("top", r == r0), ("bottom", r == r1), ("left", c == c0), ("right", c == c1)) if on}
                        if edges:
                            fmt = self.wb.add_format({**edges, **{f"{k}_color": self.theme.pop for k in edges}})
                            ws.conditional_format(xl_rowcol_to_cell(r, c), {"type": "formula", "criteria": "=TRUE", "format": fmt})
        self.wb.close()

    def fmt(self, font=BODY, size=11, bold=False, color=None, bg=None, num=None, border=False, align=None,
            valign="vcenter", italic=False, wrap=False, gutter=False, rule=False):
        """border=True: white cell with a thin light-grey grid (Logan's table look). rule=True: only a hairline underneath."""
        key = (font, size, bold, color, bg, num, border, align, valign, italic, wrap, gutter, rule)
        if key not in self._fmt:
            props = {"font_name": font, "font_size": size, "bold": bold, "italic": italic,
                     "font_color": color or self.theme.ink, "valign": valign, "text_wrap": wrap}
            if bg or border:
                props["bg_color"] = bg or "#FFFFFF"
            if num:
                props["num_format"] = num
            if border:
                props.update(border=1, border_color=GRID)
            elif rule:
                props.update(bottom=1, bottom_color=self.theme.soft)
            if align or border:
                props["align"] = align or "center"  # tables read centred by default
            if gutter:  # thick white side borders: visual gaps between cards on a tight grid
                props.update(left=5, left_color="#FFFFFF", right=5, right_color="#FFFFFF")
            self._fmt[key] = self.wb.add_format(props)
        return self._fmt[key]

    def sheet(self, name: str, tab_color: str | None = None):
        ws = self.wb.add_worksheet(name)
        ws.hide_gridlines(2)
        ws.set_column(0, 0, 3)  # left gutter
        ws.fit_to_pages(1, 0)
        ws.set_landscape()
        if tab_color:
            ws.set_tab_color(tab_color)
        return ws


def role(book: Book, ws, rng: str, kind: str):
    book.roles.append((ws.name, rng, kind))


def label(book: Book, ws, cell: str, text: str, fmt=None):
    book.labels.append(text)
    ws.write_string(cell, text, fmt or book.fmt())


def record(book: Book, ws, f: str):
    book.formulas.append(f)
    book.by_sheet.setdefault(ws.name, []).append(f)


def formula(book: Book, ws, cell: str, f: str, fmt=None):
    record(book, ws, f)
    ws.write_formula(cell, f, fmt or book.fmt())


def title_band(book: Book, ws, title: str, subtitle: str, width_cols: int = 10):
    """Tinted band across the top of a tab, title and subtitle merged and centred over its full width."""
    t = book.theme
    for r in range(0, 3):
        ws.set_row(r, 34 if r == 1 else 18)
        for c in range(1, width_cols + 1):
            ws.write_blank(r, c, None, book.fmt(bg=t.bg))
    book.labels += [title, subtitle]
    role(book, ws, f"B1:{cell(2, width_cols)}", "band")
    ws.merge_range(1, 1, 1, width_cols, title, book.fmt(font=HEAD, size=22, bg=t.bg, align="center"))
    ws.merge_range(2, 1, 2, width_cols, subtitle, book.fmt(size=11, color=t.muted, bg=t.bg, italic=True, align="center"))


def kpi_card(book: Book, ws, row: int, col: int, label_text: str, f: str, num_format: str = "$#,##0.00",
             emphasis: bool = False, width: int = 3, gutter: bool = False):
    """2 rows x `width` cols card: small label above a large Georgia number. emphasis = the hero number (accent card)."""
    t = book.theme
    bg, lab, val = (t.accent, "#FFFFFF", "#FFFFFF") if emphasis else (t.soft, t.muted, t.ink)
    book.labels.append(label_text)
    ws.merge_range(row, col, row, col + width - 1, label_text,
                   book.fmt(size=11, bold=True, color=lab, bg=bg, gutter=gutter, align="center"))
    record(book, ws, f)
    vf = book.fmt(font=HEAD, size=24, bg=bg, color=val, num=num_format, gutter=gutter, align="center")
    ws.merge_range(row + 1, col, row + 1, col + width - 1, "", vf)
    role(book, ws, f"{cell(row, col)}:{cell(row + 1, col + width - 1)}", "hero" if emphasis else "card")
    ws.write_formula(row + 1, col, f, vf)
    ws.set_row(row, 22)
    ws.set_row(row + 1, 38)


def table(book: Book, ws, row: int, col: int, headers: list[str], widths: list[int], rows: int, freeze: bool = False):
    t = book.theme
    for i, (h, w) in enumerate(zip(headers, widths)):
        ws.set_column(col + i, col + i, w)
        book.labels.append(h)
        ws.write_string(row, col + i, h, book.fmt(bold=True, color="#FFFFFF", bg=t.accent, align="center"))
    role(book, ws, f"{cell(row, col)}:{cell(row, col + len(headers) - 1)}", "header")
    for r in range(1, rows + 1):
        for i in range(len(headers)):
            ws.write_blank(row + r, col + i, None, book.fmt(border=True))
    if freeze:  # off by default: a frozen header draws a thick grey divider across the whole sheet
        ws.freeze_panes(row + 1, 0)


def dropdown(book: Book, ws, cell_range: str, options):
    src = options if isinstance(options, str) else list(options)
    ws.data_validation(cell_range, {"validate": "list", "source": src, "ignore_blank": True})


def area(book: Book, ws, full: str, view: str):
    """Print area: the whole tab normally; for screenshot builds, just the top `view`, fitted to one page."""
    if book.render:
        ws.print_area(view)
        ws.fit_to_pages(1, 1)
    else:
        ws.print_area(full)


def bar(value_ref: str, max_ref: str, width: int = 10) -> str:
    n = f"ROUND({value_ref}/{max_ref}*{width},0)"
    return f'=IFERROR(REPT("█",{n})&REPT("░",{width}-{n}),"")'


def cell(row: int, col: int) -> str:
    return xl_rowcol_to_cell(row, col)


def mlabel(book: Book, ws, rng: str, text: str, fmt):
    """Merged label: use it so a title or header looks centred over the columns it covers."""
    book.labels.append(text)
    ws.merge_range(rng, text, fmt)


def mformula(book: Book, ws, rng: str, f: str, fmt):
    ws.merge_range(rng, "", fmt)
    formula(book, ws, rng.split(":")[0], f, fmt)


def section(book: Book, ws, rng: str, text: str):
    """Centered section title over a block of the grid (Georgia, bold)."""
    book.labels.append(text)
    ws.merge_range(rng, text, book.fmt(font=HEAD, size=15, bold=True, align="center"))


def start_here(book: Book, ws, welcome: tuple[str, str], steps: list[tuple[str, str]], you_type: list[str], automated: list[str],
               ticks: tuple[str, list[str]], faq: list[tuple[str, str]], footer: list[str]):
    """First tab: welcome band, 4 step cards, what you type vs what's automatic, what a tick changes, FAQ, footer notes.
    Grid is columns B..I (8 columns of equal width); every string is recorded for the copy lints."""
    t, W = book.theme, 8
    title_band(book, ws, welcome[0], welcome[1], width_cols=W)
    ws.set_column(1, W, 17)

    def put(r0, c0, r1, c1, text, f):
        book.labels.append(text)
        if (r0, c0) == (r1, c1):
            ws.write_string(r0, c0, text, f)
        else:
            ws.merge_range(r0, c0, r1, c1, text, f)

    def heading(r, text):
        put(r, 1, r, W, text.upper(), book.fmt(font=HEAD, size=13, bold=True, rule=True))
        ws.set_row(r, 26)

    r = 4
    heading(r, "How it works")
    r += 2
    for i, (title, text) in enumerate(steps[:4]):
        c = 1 + 2 * i
        put(r, c, r, c + 1, f"STEP {i + 1}", book.fmt(size=10, bold=True, color=t.accent, bg=t.soft, gutter=True, align="center"))
        put(r + 1, c, r + 1, c + 1, title, book.fmt(font=HEAD, size=15, bg=t.soft, gutter=True, align="center"))
        put(r + 2, c, r + 3, c + 1, text, book.fmt(size=11, color=t.muted, bg=t.soft, gutter=True, align="center", wrap=True, valign="top"))
        role(book, ws, f"{cell(r, c)}:{cell(r + 3, c + 1)}", "card")
    for k, h in enumerate((22, 30, 24, 24)):
        ws.set_row(r + k, h)
    r += 5

    heading(r, "What you type, what's automatic")
    r += 2
    for c0, head, items, bg in ((1, "YOU TYPE", you_type, None), (5, "AUTOMATIC", automated, t.soft)):
        put(r, c0, r, c0 + 3, head, book.fmt(size=10, bold=True, color="#FFFFFF" if bg else t.ink, bg=t.accent if bg else None, gutter=True, align="center", border=True))
        put(r + 1, c0, r + 1, c0 + 3, "\n".join(f"• {x}" for x in items),
            book.fmt(size=12, bg=bg, gutter=True, wrap=True, valign="vcenter", border=True))
    role(book, ws, f"{cell(r, 5)}:{cell(r, 8)}", "header")
    role(book, ws, f"{cell(r + 1, 5)}:{cell(r + 1, 8)}", "card")
    ws.set_row(r, 22)
    ws.set_row(r + 1, 26 * max(len(you_type), len(automated)) + 12)
    r += 3

    heading(r, ticks[0])
    r += 2
    for line in ticks[1]:
        put(r, 1, r, W, f"→  {line}", book.fmt(size=12, color=t.ink))
        ws.set_row(r, 22)
        r += 1
    r += 1

    heading(r, "Quick answers")
    r += 2
    for q, a in faq:
        put(r, 1, r, W, q, book.fmt(size=12, bold=True))
        put(r + 1, 1, r + 1, W, a, book.fmt(size=11, color=t.muted, wrap=True, valign="top"))
        ws.set_row(r, 20)
        ws.set_row(r + 1, 24)
        ws.set_row(r + 2, 10)
        r += 3
    for line in footer:
        put(r, 1, r, W, line, book.fmt(size=11, color=t.muted, italic=True))
        r += 1
    area(book, ws, f"A1:{cell(r, W + 1)}", f"A1:{cell(r, W + 1)}")
