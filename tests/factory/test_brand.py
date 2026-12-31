import pytest

from factory import brand


def test_load_stone_theme():
    t = brand.load_theme("stone")
    assert (t.bg, t.ink, t.muted, t.accent, t.soft) == ("#F4F1EC", "#2B2A28", "#8C857B", "#7A8B74", "#E7E1D7")


def test_unknown_theme_raises():
    with pytest.raises(FileNotFoundError):
        brand.load_theme("nope")


def test_font_files_present():
    assert len(list(brand.FONT_DIR.glob("*.ttf"))) == 4
    assert brand.FONTS["excel"] == ("Georgia", "Calibri")
