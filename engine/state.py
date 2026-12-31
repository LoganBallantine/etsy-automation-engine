"""Engine state on main: the backlog position, the current spec and its status. Plain JSON."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATE = ROOT / "state.json"
STATUSES = ("proposed", "approved", "building", "draft", "rejected")


def theme_for(index: int) -> str:
    """Product 1 taupe (light brown), product 2 slate grey, alternating."""
    return "taupe" if index % 2 == 0 else "slate"


def next_candidate(backlog: list[dict], done: set[str]):
    return next((b for b in backlog if b["slug"] not in done), None)


def load(path: Path = STATE) -> dict:
    return json.loads(path.read_text()) if path.exists() else {"current": None, "done": [], "last_update_id": 0}


def save(state: dict, path: Path = STATE) -> None:
    path.write_text(json.dumps(state, indent=2) + "\n")


def product_count(products_dir: Path = ROOT.parent / "factory" / "products") -> int:
    """How many product modules exist (no imports, so the cloud routine needs no factory dependencies). Drives theme alternation."""
    return sum(1 for f in Path(products_dir).glob("*.py") if not f.name.startswith("_") and f.stem != "contract")
