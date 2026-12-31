"""What every product module must provide so the generic factory (images, pdf, seo, release, publish, checks) can use it."""
import re
from pathlib import Path

REQUIRED = ["SLUG", "TITLE", "SECTION", "TAXONOMY_ID", "SALE_PCT", "PRICE_NZD_LIST", "PRICE_NZD_SALE", "USD_TARGET_AFTER_SALE", "TABS", "KEYWORDS", "TAG_CORE",
            "TAG_EXCLUDE", "FEATURES", "BADGES", "EDITION", "HERO_PROMISE", "HERO_FIT", "SIGNATURE", "CALLOUTS", "EXTRA_CALLOUTS",
            "PERSONALIZE", "INTERNATIONAL", "INCLUDED", "BONUSES", "CHECKLIST", "FIT_HEADLINE", "FIT_FOR", "COVER_WALL", "FAQ_INTRO",
            "FAQ", "FAQ_MORE", "PROOF_LINE", "EFFORT_LINE", "HERO_LINE", "STEPS", "VIDEO_CHIPS", "INTERACT", "TAB_CAPTIONS", "TOUR",
            "FIXTURE", "DASH"]
FUNCTIONS = ["build", "expected", "cases"]


def check(module) -> list[str]:
    probs = [f"missing {n}" for n in REQUIRED if not hasattr(module, n)]
    probs += [f"missing function {n}()" for n in FUNCTIONS if not callable(getattr(module, n, None))]
    if getattr(module, "COVER_WALL", None) not in ("taupe", "slate"):
        probs.append("COVER_WALL must be 'taupe' or 'slate'")
    if hasattr(module, "TABS") and hasattr(module, "INTERACT"):
        for step in module.INTERACT:
            target = step[1] if len(step) > 1 else ""
            if "!" in str(target) and str(target).split("!")[0] not in module.TABS:
                probs.append(f"INTERACT targets unknown tab {str(target).split('!')[0]}")
    try:
        if round(module.PRICE_NZD_LIST * (1 - module.SALE_PCT / 100), 2) != module.PRICE_NZD_SALE:
            probs.append("price: PRICE_NZD_LIST x (1 - SALE_PCT) must equal PRICE_NZD_SALE")
    except AttributeError:
        pass
    f = getattr(module, "__file__", None)
    if f and Path(f).exists() and "TODO(spec)" in Path(f).read_text():
        probs.append("unfinished: TODO(spec) markers remain in the product module")
    return probs
