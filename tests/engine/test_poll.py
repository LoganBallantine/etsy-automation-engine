from engine import poll
from engine.tg import Decision

S = lambda **k: {"current": {"slug": "a", "status": "proposed", "notes": []}, "done": [], "last_update_id": 0, **k}


def test_ok_approves_current_once_even_if_replayed():
    s, msgs = poll.apply(S(), [Decision(5, "ok", ""), Decision(5, "ok", "")])
    assert s["current"]["status"] == "approved" and len(msgs) == 1 and s["last_update_id"] == 5
    s2, msgs2 = poll.apply(s, [Decision(5, "ok", "")])
    assert s2 == s and msgs2 == []


def test_no_rejects_and_advances_backlog():
    s, msgs = poll.apply(S(), [Decision(1, "no", "")])
    assert s["current"] is None and s["done"] == ["a"] and "rejected" in msgs[0].lower()


def test_text_records_note_and_reopens():
    s, msgs = poll.apply(S(), [Decision(1, "text", "add a debt tab")])
    assert s["current"]["notes"] == ["add a debt tab"] and s["current"]["revise"] is True and s["current"]["status"] == "proposed"


def test_ok_with_nothing_proposed_replies_nothing_to_approve():
    s, msgs = poll.apply(S(current=None), [Decision(1, "ok", "")])
    assert s["current"] is None and "nothing to approve" in msgs[0].lower()
    s, msgs = poll.apply(S(current={"slug": "a", "status": "building", "notes": []}), [Decision(2, "ok", "")])
    assert s["current"]["status"] == "building" and "nothing to approve" in msgs[0].lower()


def test_empty_text_command_is_refused():
    assert poll.empty_text({"update_id": 1, "message": {"chat": {"id": 7}, "text": "/text"}}, chat=7)
    assert not poll.empty_text({"update_id": 1, "message": {"chat": {"id": 7}, "text": "/text hi"}}, chat=7)


def test_decide_applies_a_local_decision_with_the_next_update_id(tmp_path):
    from engine import state
    p = tmp_path / "s.json"; s = state.load(p); s["current"] = {"slug": "a", "status": "proposed", "notes": []}; s["last_update_id"] = 10; state.save(s, p)
    msg = poll.decide("ok", "", state_path=p)
    assert state.load(p)["current"]["status"] == "approved" and state.load(p)["last_update_id"] == 11 and "Approved" in msg
    assert "word" in poll.decide("text", "", state_path=p).lower()  # empty /text refused
