import subprocess

import pytest

from factory import pdf
from factory.brand import load_theme

THEME = load_theme("stone")
PRODUCT = {"title": "Simple Paycheck Budget", "sheets_link": "https://docs.google.com/spreadsheets/d/AAA/copy",
           "excel_link": "https://drive.google.com/uc?export=download&id=BBB", "preview": None}


def text(p):
    return subprocess.run(["pdftotext", str(p), "-"], capture_output=True, text=True, check=True).stdout


def flat(p):
    return "".join(text(p).upper().split())  # tracked-out labels extract with gaps


def pages(p):
    out = subprocess.run(["pdfinfo", str(p)], capture_output=True, text=True, check=True).stdout
    return int(next(l for l in out.splitlines() if l.startswith("Pages:")).split()[1])


def links(p):
    raw = subprocess.run(["strings", str(p)], capture_output=True, text=True, check=True).stdout
    return raw


@pytest.fixture(scope="module")
def review(tmp_path_factory):
    return pdf.review_pdf(THEME, tmp_path_factory.mktemp("r") / "review.pdf")


@pytest.fixture(scope="module")
def templates(tmp_path_factory):
    return pdf.templates_pdf([PRODUCT], THEME, tmp_path_factory.mktemp("t") / "templates.pdf")


def test_review_pdf_is_one_page_with_thanks_ask_and_shop_name(review):
    t = flat(review)
    assert pages(review) == 1
    assert "THANKYOU" in t and "LEAVEAREVIEW" in t and "UNTITLEDLEDGER" in t
    assert "etsy.com/your/purchases" in text(review)


def test_review_pdf_puts_the_hope_line_on_its_own_line(review):
    lines = [l.strip() for l in text(review).splitlines()]
    assert "We hope this template makes life a little easier." in lines  # its own line, not wrapped mid-sentence


def test_review_pdf_asks_honestly_without_incentives_or_gating(review):
    t = text(review).lower()
    for banned in ("discount", "free", "coupon", "in exchange", "5 star", "five star", "unhappy", "message us first"):
        assert banned not in t, banned


def test_templates_pdf_has_separate_excel_and_sheets_buttons(templates):
    t = flat(templates)
    assert pages(templates) == 1
    assert "EXCEL" in t and "GOOGLESHEETS" in t
    assert "OPENINGOOGLESHEETS" in t and "DOWNLOADFOREXCEL" in t


def test_templates_pdf_links_point_at_the_real_urls(templates):
    raw = links(templates)
    assert "docs.google.com/spreadsheets/d/AAA/copy" in raw and "drive.google.com/uc?export=download&id=BBB" in raw


def test_both_pdfs_show_the_shop_name_and_drop_old_lines(review, templates):
    for p in (review, templates):
        t = text(p).lower()
        assert "untitledledger" in t
        assert "stuck" not in t and "video guide" not in t and "message us" not in t


@pytest.mark.parametrize("field", ["sheets_link", "excel_link"])
@pytest.mark.parametrize("bad", ["[GOOGLE SHEETS LINK – added at release]", "", "http://x"])
def test_templates_pdf_rejects_placeholder_links(tmp_path, field, bad):
    with pytest.raises(ValueError):
        pdf.templates_pdf([{**PRODUCT, field: bad}], THEME, tmp_path / "t.pdf")


@pytest.fixture(scope="module")
def combined(tmp_path_factory):
    return pdf.combined([PRODUCT], THEME, tmp_path_factory.mktemp("c") / "both.pdf")


def page_text(p, n):
    return subprocess.run(["pdftotext", "-f", str(n), "-l", str(n), str(p), "-"], capture_output=True, text=True, check=True).stdout


def test_one_pdf_two_pages_thanks_and_review_first_then_the_templates(combined):
    assert pages(combined) == 2
    p1, p2 = "".join(page_text(combined, 1).upper().split()), "".join(page_text(combined, 2).upper().split())
    assert "THANKYOU" in p1 and "LEAVEAREVIEW" in p1 and "DOWNLOADFOREXCEL" not in p1
    assert "DOWNLOADFOREXCEL" in p2 and "OPENINGOOGLESHEETS" in p2 and "LEAVEAREVIEW" not in p2


def test_combined_pdf_keeps_every_link_and_shows_the_shop_name_on_both_pages(combined):
    raw = links(combined)
    for want in ("etsy.com/your/purchases", "docs.google.com/spreadsheets/d/AAA/copy", "drive.google.com/uc?export=download&id=BBB"):
        assert want in raw
    assert all("untitledledger" in page_text(combined, n).lower() for n in (1, 2))


def test_page_one_points_to_the_next_page_not_a_second_pdf(combined):
    t = " ".join(page_text(combined, 1).split()).lower()
    assert "next page" in t and "next pdf" not in t


def _corner_luminance(pdf_path, page, tmp_path):
    from PIL import Image
    base = tmp_path / f"pg{page}"
    subprocess.run(["pdftoppm", "-r", "40", "-f", str(page), "-l", str(page), "-png", str(pdf_path), str(base)], check=True)
    im = Image.open(next(tmp_path.glob(f"pg{page}*.png"))).convert("L")
    w, h = im.size
    pts = [(4, h // 2), (w - 5, h // 2), (4, h - 6), (w - 5, h - 6)]
    return sum(im.getpixel(p) for p in pts) / len(pts)


def test_both_pages_sit_on_the_grey_wall_like_the_banner_not_plain_white(combined, tmp_path):
    for n in (1, 2):
        lum = _corner_luminance(combined, n, tmp_path)
        assert 150 <= lum <= 247, (n, lum)


def test_page_one_is_laid_out_as_a_card_with_a_clear_hierarchy(combined):
    t = page_text(combined, 1)
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    assert "A small shop like ours runs on orders like yours." in lines and "So thank you." not in lines
    assert lines.index("A small shop like ours runs on orders like yours.") < lines.index("Could you leave a short review?")
    assert "We hope this template makes life a little easier." in lines


def test_the_pdf_stays_small(combined):
    assert combined.stat().st_size < 2_500_000


def test_the_wall_is_smooth_no_grain_texture_and_no_filters_that_render_as_boxes():
    from pathlib import Path
    html = (Path(pdf.__file__).parent / "templates" / "pdf_base.html").read_text()
    assert "feTurbulence" not in html and "blur(" not in html and "noise" not in html


def test_page_two_uses_the_same_card_as_page_one(combined):
    from pathlib import Path
    t = page_text(combined, 2)
    assert "Simple Paycheck Budget" in t and "DOWNLOAD FOR EXCEL" in t.upper()
