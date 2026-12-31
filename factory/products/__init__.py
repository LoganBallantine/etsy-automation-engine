"""Product registry: every module in this package that defines SLUG. New products are scaffolded here (see _scaffold)."""
import importlib
import pkgutil
import sys
from pathlib import Path

_SKIP = {"contract"}


def _load() -> dict:
    mods = []
    for m in pkgutil.iter_modules([str(Path(__file__).parent)]):
        if m.name.startswith("_") or m.name in _SKIP:
            continue
        mod = importlib.import_module(f"{__name__}.{m.name}")
        if hasattr(mod, "SLUG"):
            mods.append(mod)
    mods.sort(key=lambda mod: Path(mod.__file__).stat().st_mtime)  # oldest first, newest last
    return {m.SLUG: m for m in mods}


REGISTRY = _load()


def pick(argv: list[str] | None = None):
    """The product a script should work on: `--product <slug>` (removed from argv), else the newest product."""
    argv = sys.argv if argv is None else argv
    if "--product" in argv:
        i = argv.index("--product"); slug = argv[i + 1]; del argv[i:i + 2]
        return REGISTRY[slug]
    return list(REGISTRY.values())[-1]
