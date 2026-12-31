from engine import state

BL = [{"slug": "a"}, {"slug": "b"}, {"slug": "c"}]


def test_theme_alternates_taupe_slate():
    assert [state.theme_for(i) for i in range(4)] == ["taupe", "slate", "taupe", "slate"]


def test_next_candidate_skips_done_in_order():
    assert state.next_candidate(BL, set())["slug"] == "a"
    assert state.next_candidate(BL, {"a"})["slug"] == "b"
    assert state.next_candidate(BL, {"a", "b", "c"}) is None


def test_load_save_roundtrip_and_default(tmp_path):
    p = tmp_path / "s.json"
    assert state.load(p) == {"current": None, "done": [], "last_update_id": 0}
    s = state.load(p); s["done"].append("a"); state.save(s, p)
    assert state.load(p)["done"] == ["a"]


def test_product_count_counts_modules_only(tmp_path):
    for n in ("__init__.py", "_scaffold.py", "contract.py", "paycheck_simple.py", "task_tracker.py"):
        (tmp_path / n).write_text("")
    assert state.product_count(tmp_path) == 2
    assert state.product_count() >= 1  # the real folder has product 1
