import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Config:
    keystring: str
    tracked_shops: list[str]
    alert_email: str
    db_path: Path
    api_key_format: str = "pair"


def load() -> Config:
    load_dotenv(ROOT / ".env")
    db = Path(os.getenv("DB_PATH", "tracker.db"))
    return Config(
        keystring=os.getenv("ETSY_KEYSTRING", ""),
        tracked_shops=[s.strip() for s in os.getenv("TRACKED_SHOPS", "").split(",") if s.strip()],
        alert_email=os.getenv("ALERT_EMAIL", ""),
        db_path=db if db.is_absolute() else ROOT / db,
        api_key_format=os.getenv("ETSY_API_KEY_FORMAT", "pair"),
    )
