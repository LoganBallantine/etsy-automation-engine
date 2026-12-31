import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS shops(
  shop_id INTEGER PRIMARY KEY, shop_name TEXT, url TEXT, created_ts INTEGER);
CREATE TABLE IF NOT EXISTS shop_snapshots(
  shop_id INTEGER, snap_date TEXT, transaction_sold_count INTEGER, review_count INTEGER,
  num_favorers INTEGER, listing_active_count INTEGER, run_id INTEGER,
  PRIMARY KEY(shop_id, snap_date));
CREATE TABLE IF NOT EXISTS listings(
  listing_id INTEGER PRIMARY KEY, shop_id INTEGER, title TEXT, created_ts INTEGER,
  url TEXT, primary_image_url TEXT);
CREATE TABLE IF NOT EXISTS listing_snapshots(
  listing_id INTEGER, snap_date TEXT, price_amount REAL, currency TEXT, views INTEGER,
  num_favorers INTEGER, review_count INTEGER, tags TEXT, run_id INTEGER,
  PRIMARY KEY(listing_id, snap_date));
CREATE TABLE IF NOT EXISTS fx(snap_date TEXT PRIMARY KEY, rates_json TEXT);
CREATE TABLE IF NOT EXISTS keyword_results(
  keyword TEXT, snap_date TEXT, rank INTEGER, listing_id INTEGER, shop_id INTEGER,
  price_amount REAL, currency TEXT, num_favorers INTEGER, views INTEGER, created_ts INTEGER,
  tags TEXT, total_results INTEGER, PRIMARY KEY(keyword, snap_date, rank));
CREATE TABLE IF NOT EXISTS runs(
  run_id INTEGER PRIMARY KEY, job TEXT, started_ts INTEGER, finished_ts INTEGER,
  status TEXT, error TEXT);
CREATE TABLE IF NOT EXISTS reviews(
  shop_id INTEGER, listing_id INTEGER, rating INTEGER, review TEXT, language TEXT,
  created_ts INTEGER, PRIMARY KEY(shop_id, listing_id, created_ts));
CREATE TABLE IF NOT EXISTS image_hashes(listing_id INTEGER PRIMARY KEY, phash TEXT);
CREATE TABLE IF NOT EXISTS review_fetches(listing_id INTEGER PRIMARY KEY, fetched_date TEXT);
CREATE TABLE IF NOT EXISTS shop_stats(
  shop_id INTEGER, snap_date TEXT, shop_name TEXT, sold INTEGER, reviews INTEGER, listing_count INTEGER,
  created_ts INTEGER, PRIMARY KEY(shop_id, snap_date));
CREATE TABLE IF NOT EXISTS trends_cache(keyword TEXT, geo TEXT, fetched_date TEXT, json TEXT, PRIMARY KEY(keyword, geo));
CREATE TABLE IF NOT EXISTS quick_cache(key TEXT, day TEXT, json TEXT, PRIMARY KEY(key, day));
CREATE TABLE IF NOT EXISTS google_suggest(keyword TEXT, gl TEXT, fetched_date TEXT, json TEXT, PRIMARY KEY(keyword, gl));
CREATE TABLE IF NOT EXISTS google_volume(keyword TEXT PRIMARY KEY, avg_monthly TEXT, avg_monthly_mid INTEGER, competition TEXT,
  yoy_change TEXT, low_bid REAL, high_bid REAL, imported_date TEXT, source TEXT);
"""


def connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(SCHEMA)
    _migrate(conn)
    return conn


MIGRATIONS = {"listing_snapshots": [("sale_amount", "REAL"), ("discount_pct", "INTEGER")]}


def _migrate(conn) -> None:
    """Additive column migrations for DBs created before a column existed."""
    for table, cols in MIGRATIONS.items():
        have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        for name, typ in cols:
            if name not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {typ}")
    conn.commit()
