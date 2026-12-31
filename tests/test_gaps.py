import pytest
import responses

from etsy.client import BASE, Etsy
from intel import gaps
from intel.db import connect


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path / "t.db")
    c.execute("insert into listings values (1,7,'Budget Planner',0,'u',null)")
    c.execute("insert into listings values (2,8,'Debt Tracker',0,'u',null)")
    return c


def rev(conn, lid, rating, text, shop=7, ts=1):
    conn.execute("insert into reviews values (?,?,?,?, 'en', ?)", (shop, lid, rating, text, ts))


def test_low_rating_sentences_kept(conn):
    rev(conn, 1, 3, "It is fine. Formulas broke after March.")
    got = [s.sentence for s in gaps.snippets(conn, shop_id=7)]
    assert got == ["It is fine.", "Formulas broke after March."]


def test_five_star_wish_sentence_kept(conn):
    rev(conn, 1, 5, "Love it! I wish it had a biweekly tab.")
    assert [s.sentence for s in gaps.snippets(conn, shop_id=7)] == ["I wish it had a biweekly tab."]


def test_five_star_plain_praise_dropped(conn):
    rev(conn, 1, 5, "Love it! So pretty and easy.")
    assert gaps.snippets(conn, shop_id=7) == []


def test_filter_by_keyword_joins_keyword_results(conn):
    rev(conn, 1, 2, "Confusing setup.")
    rev(conn, 2, 2, "Missing a payoff chart.", shop=8)
    conn.execute("insert into keyword_results values ('debt snowball','2026-11-22',1,2,8,10,'USD',0,0,0,'[]',5)")
    got = gaps.snippets(conn, keyword="debt snowball")
    assert [(s.title, s.sentence) for s in got] == [("Debt Tracker", "Missing a payoff chart.")]


@responses.activate
def test_fetch_keyword_reviews_skips_recently_fetched(conn, fake_keyring):
    fake_keyring[("etsy-automation", "etsy_shared_secret")] = "SEC"
    api = Etsy("KEY", min_interval=0)
    conn.execute("insert into keyword_results values ('k','2026-11-22',1,2,8,10,'USD',0,0,0,'[]',5)")
    responses.get(BASE + "/listings/2/reviews", json={"count": 1, "results": [
        {"shop_id": 8, "listing_id": 2, "rating": 4, "review": "Wish it did weekly.", "language": "en", "create_timestamp": 5}]})
    gaps.fetch_keyword_reviews(conn, api, "k", "2026-11-22")
    gaps.fetch_keyword_reviews(conn, api, "k", "2026-11-29")
    assert len(responses.calls) == 1
    assert conn.execute("select count(*) from reviews where listing_id=2").fetchone()[0] == 1
