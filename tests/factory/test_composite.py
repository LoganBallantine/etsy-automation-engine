import subprocess
from types import SimpleNamespace

import pytest

from factory import composite
from factory.brand import load_theme

PRODUCT = SimpleNamespace(TITLE="Simple Paycheck Budget", BADGES=["BILLS SORTED", "2-MIN SETUP", "EXCEL + SHEETS"],
                          VIDEO_CHIPS=["Bills sorted by paycheck", "Paid tracking built in", "Updates by itself"])


def probe(p, entry):
    return subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", f"stream={entry}:format=duration",
                           "-of", "csv=p=0", str(p)], capture_output=True, text=True, check=True).stdout.split()


@pytest.fixture(scope="module")
def raw(tmp_path_factory):
    p = tmp_path_factory.mktemp("raw") / "raw.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=1280x720:d=30:r=25", "-pix_fmt", "yuv420p", str(p)], check=True)
    return p


@pytest.fixture(scope="module")
def made(raw, tmp_path_factory):
    return composite.compose(raw, PRODUCT, load_theme("stone"), tmp_path_factory.mktemp("out") / "v.mp4")


def test_output_is_4_3_and_etsy_length(made):
    w, h, _dur = probe(made, "width,height")[0].split(",")[0], probe(made, "width,height")[0].split(",")[1], None
    assert (w, h) == ("1280", "960")
    assert 5 <= float(probe(made, "width,height")[-1]) <= 15.1


def frame(p, t, out):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(t), "-i", str(p), "-frames:v", "1", str(out)], check=True)
    return out.read_bytes()


def test_chips_appear_over_time_and_end_card_differs(made, tmp_path):
    early, mid, end = frame(made, 0.3, tmp_path / "a.png"), frame(made, 9, tmp_path / "b.png"), frame(made, 13.5, tmp_path / "c.png")
    assert early != mid != end and early != end


def test_screen_rect_sits_inside_the_frame():
    x, y, w, h = composite.screen_rect()
    assert 0 <= x and 0 <= y and x + w <= composite.W and y + h <= composite.H and abs(w / h - 16 / 10) < 0.02


def test_speed_counts_only_the_footage_after_the_trimmed_start():
    assert composite.speed_for(40.0, 25.0) == pytest.approx(1.5)   # 15 s of real session over the 10 s window
    assert composite.speed_for(8.0, 0.0) == 1.0                    # short sessions are never slowed down


def test_compose_trims_the_loading_seconds(tmp_path):
    raw = tmp_path / "r.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=1280x720:d=30:r=25", "-pix_fmt", "yuv420p", str(raw)], check=True)
    out = composite.compose(raw, PRODUCT, load_theme("stone"), tmp_path / "t.mp4", start=12.0)
    assert 5 <= float(probe(out, "width,height")[-1]) <= 15.1
