"""Start a new product from product 1 (the template): same structure, same factory, only this product's words and workbook change."""
import re
from pathlib import Path

from engine.spec import _line, sections

HERE = Path(__file__).parent
TEMPLATE = HERE / "paycheck_simple.py"
HEADER = '''# TODO(spec): scaffolded from paycheck_simple.py on the winning title, tags, price and theme in the spec.
# TODO(spec): replace the workbook logic (schedule/assignments/expected/_setup/_bills/_calc/_paychecks/_savings/_dashboard/build/cases),
# TODO(spec): the model, and every product-copy constant (FEATURES, CALLOUTS, FAQ, TAB_CAPTIONS, INTERACT, FIXTURE ...) for this product.
# TODO(spec): delete these lines only when the contract (python -m factory contract <slug>) and the verification stack pass.
'''


def new(slug: str, spec_path: Path, dest: Path = HERE) -> Path:
    out = Path(dest) / f"{slug.replace('-', '_')}.py"
    if out.exists():
        raise FileExistsError(out)
    sec = sections(Path(spec_path).read_text())
    seo, price = sec["SEO pack"], sec["Price"]
    title = _line(seo, "Title")
    tags = [t.strip() for t in _line(seo, "Tags").split(",") if t.strip()]
    sale = re.search(r"US\$[\d.]+\s*\(NZ\$(\d+(?:\.\d+)?)\)", price).group(1)
    lst = re.search(r"list NZ\$(\d+(?:\.\d+)?)", price).group(1)
    usd = re.search(r"US\$(\d+(?:\.\d+)?)", price).group(1)
    wall = _line(sec["Theme"], "Theme").lower()
    src = TEMPLATE.read_text()
    for pat, rep in [(r'^SLUG = ".*"$', f'SLUG = "{slug}"'), (r'^TITLE = ".*"$', f'TITLE = "{title.split(" for ")[0].split(",")[0]}"'),
                     (r'^COVER_WALL = "\w+".*$', f'COVER_WALL = "{wall}"'), (r"^PRICE_NZD_SALE = [\d.]+", f"PRICE_NZD_SALE = {sale}"),
                     (r"^PRICE_NZD_LIST = [\d.]+", f"PRICE_NZD_LIST = {lst}"),
                     (r"^USD_TARGET_AFTER_SALE = [\d.]+", f"USD_TARGET_AFTER_SALE = {usd}"), (r"^KEYWORDS = \[.*\]$", f"KEYWORDS = {tags[:5]!r}")]:
        src, n = re.subn(pat, rep, src, count=1, flags=re.M)
        assert n, f"template line not found: {pat}"
    out.write_text(HEADER + src)
    return out
