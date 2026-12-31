import json

from engine import propose, state

GOODC = dict(top3_revenue_usd=[2500, 2200, 2100], units_per_month=300, gaps=[{"theme": "t", "count": 3}], rebuildable=True, uncontested=False)
BL = [{"slug": "a"}, {"slug": "b"}]


class Env:
    def __init__(self, tmp_path, cur=None, spec_ok=True):
        self.sent = []; self.state_p = tmp_path / "state.json"; self.skip_p = tmp_path / "skipped.json"
        self.specs = tmp_path / "specs"; self.specs.mkdir()
        s = state.load(self.state_p); s["current"] = cur; state.save(s, self.state_p)
        self.kw = dict(send=self.sent.append, state_path=self.state_p, skipped_path=self.skip_p, specs_dir=self.specs, backlog=BL,
                       index=1, validate=lambda p, index: [] if spec_ok else ["bad"], preview=lambda p: "PREVIEW")

    def write(self, slug, cand):
        (self.specs / f"{slug}.md").write_text("x"); (self.specs / f"{slug}.json").write_text(json.dumps(cand))


def test_waits_and_reminds_when_a_spec_is_pending(tmp_path):
    e = Env(tmp_path, cur={"slug": "a", "status": "proposed", "notes": []})
    assert propose.next_step(**{k: e.kw[k] for k in ("state_path", "backlog")})["action"] == "wait"
    assert propose.run("b", **e.kw) == "waiting" and "waiting" in e.sent[0].lower()


def test_failing_gate_skips_to_next_and_records_reason(tmp_path):
    e = Env(tmp_path); e.write("a", {**GOODC, "top3_revenue_usd": [100, 90, 80]})
    assert propose.run("a", **e.kw) == "skipped"
    assert "a" in state.load(e.state_p)["done"] and json.loads(e.skip_p.read_text())["a"]
    assert propose.next_step(state_path=e.state_p, backlog=BL)["slug"] == "b"


def test_proposed_spec_sets_state_and_sends_preview(tmp_path):
    e = Env(tmp_path); e.write("a", GOODC)
    assert propose.run("a", **e.kw) == "proposed"
    cur = state.load(e.state_p)["current"]
    assert cur["slug"] == "a" and cur["status"] == "proposed" and e.sent == ["PREVIEW"]


def test_invalid_spec_is_refused_not_sent(tmp_path):
    e = Env(tmp_path, spec_ok=False); e.write("a", GOODC)
    assert propose.run("a", **e.kw) == "invalid" and e.sent == [] and state.load(e.state_p)["current"] is None


def test_nothing_passes_tells_logan(tmp_path):
    e = Env(tmp_path); s = state.load(e.state_p); s["done"] = ["a", "b"]; state.save(s, e.state_p)
    assert propose.next_step(state_path=e.state_p, backlog=BL)["action"] == "empty"
    assert propose.run(None, **e.kw) == "empty" and "backlog" in e.sent[0].lower()
