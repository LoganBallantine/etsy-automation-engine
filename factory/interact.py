"""Record a real session in the shipped Google Sheet (typing, ticking) for the listing video.
Runs in a persistent Chrome profile you log into once (`python -m factory interact-login`)."""
import datetime as dt
import re
import tempfile
import time
from pathlib import Path
from typing import NamedTuple

PROFILE = Path.home() / ".untitledledger-chrome"


class Recording(NamedTuple):
    path: Path
    start: float  # seconds of loading to cut from the front of the raw video


class Action(NamedTuple):
    kind: str    # type | view
    target: str  # 'Tab!A1'
    value: str


def _fill(text: str, today: dt.date) -> str:
    from xlsxwriter.utility import xl_col_to_name
    day_col = lambda d: xl_col_to_name(2 + d - 1)  # habit day 1 sits in column C
    other = today.day - 1 if today.day > 1 else today.day + 1
    text = re.sub(r"\{today\+(\d+)\}", lambda m: (today + dt.timedelta(days=int(m[1]))).isoformat(), text)
    return (text.replace("{today}", today.isoformat()).replace("{daycol2}", day_col(other)).replace("{daycol}", day_col(today.day)))


def script_for(product, today: dt.date | None = None) -> list[Action]:
    """Product's INTERACT list with {today}, {today+N}, {daycol}, {daycol2} resolved against the date the Sheet itself uses."""
    today = today or dt.date.today()
    return [Action(k, _fill(t, today), _fill(v, today)) for k, t, v, *_ in product.INTERACT]


def _launch(pw, profile: Path, headless: bool = False, **kw):
    return pw.chromium.launch_persistent_context(
        str(profile), channel="chrome", headless=headless, ignore_default_args=["--enable-automation"],
        args=["--disable-blink-features=AutomationControlled"], **kw)


def login(profile: Path = PROFILE) -> None:
    """Open Chrome on Google Sheets; sign in by hand, then close the window."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        ctx = _launch(pw, profile)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://docs.google.com/spreadsheets/")
        page.wait_for_event("close", timeout=0)
        ctx.close()


# Hide the Google account photo in the top-right corner (and its label) for the whole recording, even when Sheets re-renders.
HIDE_PROFILE_JS = """(() => { const hide = () => {
  document.querySelectorAll('img').forEach(i => { const r = i.getBoundingClientRect();
    if (r.width && r.top < 70 && r.left > innerWidth - 160) i.style.visibility = 'hidden'; });
  document.querySelectorAll('[aria-label^="Google Account"]').forEach(e => { e.style.visibility = 'hidden'; }); };
  hide(); if (!window.__ulHide) window.__ulHide = setInterval(hide, 250); })()"""

def enter_value(page, a: Action) -> None:
    """Type a value into the selected cell. Tick cells are dropdowns: typing the tick only opens the menu, so open it and pick the option."""
    if a.value == "✓":
        page.keyboard.press("Enter")
        page.wait_for_timeout(500)
        page.get_by_text("✓", exact=True).last.click()
        page.wait_for_timeout(900)
    else:
        page.keyboard.type(a.value, delay=80)
        page.keyboard.press("Enter")
        page.wait_for_timeout(700)


def record(sheet_url: str, actions: list[Action], profile: Path = PROFILE, size=(1280, 720)) -> Recording:
    """Returns the raw .webm. The caller points this at a throwaway COPY of the sheet, never the shipped one."""
    from playwright.sync_api import sync_playwright
    out_dir = Path(tempfile.mkdtemp(prefix="ul-rec-"))
    with sync_playwright() as pw:
        ctx = _launch(pw, profile, headless=True, viewport={"width": size[0], "height": size[1]},
                      record_video_dir=str(out_dir), record_video_size={"width": size[0], "height": size[1]})
        t0 = time.monotonic()
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.add_init_script(HIDE_PROFILE_JS)  # runs on every load before the page paints, so the photo is never on screen
        page.goto(sheet_url)
        page.wait_for_selector("#t-name-box", timeout=60000)
        page.evaluate(HIDE_PROFILE_JS)
        page.wait_for_timeout(2500)  # let Sheets finish drawing; everything before this is trimmed off the video
        ready = time.monotonic() - t0
        for a in actions:
            page.click("#t-name-box")
            page.keyboard.type(a.target, delay=25)
            page.keyboard.press("Enter")
            page.wait_for_timeout(500)
            if a.kind == "type":
                enter_value(page, a)
            else:
                page.wait_for_timeout(2500)
        video = page.video
        ctx.close()
        return Recording(Path(video.path()), round(ready, 2))
