from pathlib import Path

import pytest
from PIL import Image

from factory import backgrounds

SAVED = Path(__file__).resolve().parents[2] / "factory" / "assets" / "backgrounds"


def mean_rgb(im, pts):
    px = [im.getpixel((x + dx, y + dy)) for x, y in pts for dx in range(0, 20, 4) for dy in range(0, 20, 4)]
    return tuple(sum(c) / len(px) for c in zip(*px))


def test_two_variants_exist_slate_for_the_next_product_and_light_brown_for_this_one():
    assert set(backgrounds.VARIANTS) == {"slate", "taupe"}


@pytest.mark.parametrize("name", ["slate", "taupe"])
def test_each_variant_is_saved_as_a_reusable_png(name):
    p = SAVED / f"{name}.png"
    assert p.exists() and Image.open(p).size == (2700, 2025)


def test_slate_is_a_neutral_mid_grey_and_taupe_is_a_warm_light_brown():
    pts = [(60, 60), (2600, 60), (60, 1000), (2600, 1000), (60, 1900), (2600, 1900)]
    r, g, b = mean_rgb(Image.open(SAVED / "slate.png").convert("RGB"), pts)
    assert 110 <= (r + g + b) / 3 <= 185 and max(r, g, b) - min(r, g, b) < 24
    r, g, b = mean_rgb(Image.open(SAVED / "taupe.png").convert("RGB"), pts)
    assert 110 <= (r + g + b) / 3 <= 185 and r > g > b and r - b >= 18
