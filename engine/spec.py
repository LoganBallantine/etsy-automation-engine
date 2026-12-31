"""A product spec is one Markdown file with fixed headings. validate() is the gate before Logan ever sees it."""
import re
from pathlib import Path

from engine import state

HEADINGS = ["Case", "Demand", "Buyer gaps", "Teardown", "Keep-Fix-Add", "Tabs and formulas", "SEO pack",
            "Hesitation plan", "Price", "Theme"]


def sections(text: str) -> dict[str, str]:
    parts = re.split(r"^## (.+)$", text, flags=re.M)
    return {parts[i].strip(): parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}


def _line(body: str, key: str) -> str:
    m = re.search(rf"^{key}:\s*(.*)$", body, flags=re.M | re.I)
    return m.group(1).strip() if m else ""


def validate(path: Path, *, index: int) -> list[str]:
    """index = this product's position (0-based) so the theme can be checked against the alternation."""
    sec, probs = sections(Path(path).read_text()), []
    for h in HEADINGS:
        if not sec.get(h):
            probs.append(f"missing or empty section: {h}")
    d = sec.get("Demand", "")
    if not re.search(r"units/month:\s*\d", d):
        probs.append("Demand must state units/month")
    if len([r for r in d.splitlines() if r.startswith("|") and not re.match(r"\|[-| ]+\|?$", r)]) < 4:
        probs.append("Demand needs a header plus three competitor rows")
    seo = sec.get("SEO pack", "")
    title = _line(seo, "Title")
    if not title or len(title) > 140:
        probs.append("SEO title missing or over 140 characters")
    tags = [t.strip() for t in _line(seo, "Tags").split(",") if t.strip()]
    if len(tags) != 13:
        probs.append(f"need exactly 13 tags, found {len(tags)}")
    if any(len(t) > 20 for t in tags):
        probs.append("every tag must be 20 characters or fewer")
    price = sec.get("Price", "")
    if re.search(r"US\$\s?[\d.]+", price) and not re.search(r"US\$\s?[\d.]+\s*\(NZ\$\s?[\d.]+\)", price):
        probs.append("every USD figure needs NZD beside it")
    elif not re.search(r"US\$", price):
        probs.append("Price must show USD with NZD beside it")
    theme = _line(sec.get("Theme", ""), "Theme").lower()
    if theme != state.theme_for(index):
        probs.append(f"theme must be {state.theme_for(index)} for product #{index + 1}, found {theme or 'none'}")
    return probs


def preview(path: Path) -> str:
    sec = sections(Path(path).read_text())
    gap = sec.get("Buyer gaps", "").splitlines()[:3]
    tags = _line(sec.get("SEO pack", ""), "Tags")
    out = ["NEW PRODUCT PROPOSAL", Path(path).stem, "", sec.get("Case", "")[:600], "", "DEMAND", sec.get("Demand", "")[:700], "",
           "BUYER GAPS", *gap, "", "PRICE", sec.get("Price", "")[:300], "", "TITLE", _line(sec.get("SEO pack", ""), "Title"),
           "", "TAGS", tags[:400], "", "Reply /ok to build, /text <change>, or /no."]
    return "\n".join(out)[:3500]
