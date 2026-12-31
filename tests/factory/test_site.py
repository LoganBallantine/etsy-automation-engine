import re
from pathlib import Path

from factory.lint import spelling_violations

SITE = Path(__file__).resolve().parents[2] / "site"


def text(path: Path) -> str:
    return re.sub(r"<[^>]+>", " ", path.read_text())


def test_privacy_mentions_drive_file_scope():
    t = text(SITE / "privacy.html").lower()
    assert "drive.file" in t and "files it made itself" in t and "shop owner's google drive" in t


def test_privacy_covers_site_etsy_google():
    t = text(SITE / "privacy.html").lower()
    assert "etsy" in t and "google" in t and "this website" in t


def test_site_pages_us_english():
    for page in ("index.html", "privacy.html"):
        assert spelling_violations(text(SITE / page)) == [], page
