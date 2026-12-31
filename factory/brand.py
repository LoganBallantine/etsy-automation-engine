"""Theme + font sets. Excel uses Office-bundled fonts; images/PDF/video use vendored OFL fonts (baked in)."""
import json
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONT_DIR = ROOT / "factory" / "assets" / "fonts"
FONTS = {"excel": ("Georgia", "Calibri"), "image": ("Cormorant Garamond", "Lato")}


@dataclass(frozen=True)
class Theme:
    name: str
    bg: str
    ink: str
    muted: str
    accent: str
    soft: str
    pop: str = "#C98B6B"  # warm accent: the 'pop of colour' on listing images


def load_theme(name: str) -> Theme:
    path = ROOT / "themes" / f"{name}.json"
    if not path.exists():
        raise FileNotFoundError(f"no theme {name!r} in themes/")
    return Theme(**json.loads(path.read_text()))


# In-file theme picker: 4 light palettes (dark mode ships as its own reskin product).
PALETTES = {
    "Stone": {"bg": "#F4F1EC", "soft": "#E7E1D7", "accent": "#7A8B74"},
    "Sage": {"bg": "#EEF2EC", "soft": "#DCE5D8", "accent": "#5E7A62"},
    "Blush": {"bg": "#F7EEEC", "soft": "#EEDDD8", "accent": "#B47A72"},
    "Sky": {"bg": "#EDF1F5", "soft": "#DCE4EC", "accent": "#5F7E99"},
}
