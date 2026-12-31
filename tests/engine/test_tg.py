from engine import tg


class Fake:
    def __init__(self): self.calls = []
    def post(self, url, data=None, files=None, timeout=None):
        self.calls.append((url, data, files)); return type("R", (), {"json": lambda s: {"ok": True, "result": {"message_id": len(self.calls)}}, "raise_for_status": lambda s: None})()


def upd(i, text, chat=7):
    return {"update_id": i, "message": {"chat": {"id": chat}, "text": text}}


def test_parse_ok_no_text():
    assert tg.parse(upd(1, "/ok"), chat=7) == tg.Decision(1, "ok", "")
    assert tg.parse(upd(2, "/no"), chat=7).kind == "no"
    assert tg.parse(upd(3, "/text add a tab"), chat=7) == tg.Decision(3, "text", "add a tab")


def test_parse_text_requires_words():
    assert tg.parse(upd(1, "/text"), chat=7) is None and tg.parse(upd(1, "/text   "), chat=7) is None


def test_parse_ignores_other_chats_and_chatter():
    assert tg.parse(upd(1, "/ok", chat=99), chat=7) is None
    assert tg.parse(upd(1, "hello"), chat=7) is None


def test_send_splits_long_messages():
    f = Fake()
    tg.send("x" * 9000, token="T", chat=7, session=f)
    assert len(f.calls) == 3 and all(len(c[1]["text"]) <= 4000 for c in f.calls)
    assert f.calls[0][0].endswith("/botT/sendMessage")
