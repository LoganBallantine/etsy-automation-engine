from intel.db import connect

TABLES = {"shops", "shop_snapshots", "listings", "listing_snapshots", "fx",
          "keyword_results", "runs", "reviews", "image_hashes", "review_fetches", "shop_stats", "trends_cache", "quick_cache", "google_suggest", "google_volume"}


def test_connect_creates_schema_idempotently(tmp_path):
    p = tmp_path / "t.db"
    connect(p).close()
    conn = connect(p)
    names = {r[0] for r in conn.execute("select name from sqlite_master where type='table'")}
    assert names == TABLES
