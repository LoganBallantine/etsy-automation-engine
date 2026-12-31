"""Weekly proposal flow. The Claude routine researches and writes specs/<slug>.md + <slug>.json (gate facts), then runs
`python -m engine.propose <slug>`. `python -m engine.propose next` tells the routine what to do first."""
import json
import sys
from pathlib import Path

from engine import gate, spec as specmod, state, tg

ROOT = Path(__file__).resolve().parent
SPECS = ROOT / "specs"
SKIPPED = ROOT / "skipped.json"


def next_step(*, state_path=state.STATE, backlog=None) -> dict:
    s = state.load(state_path)
    backlog = backlog if backlog is not None else json.loads((ROOT / "backlog.json").read_text())
    cur = s["current"]
    if cur and cur["status"] == "proposed":
        return {"action": "wait", "slug": cur["slug"]}
    if cur and cur["status"] in ("approved", "building"):
        return {"action": "busy", "slug": cur["slug"]}
    nxt = state.next_candidate(backlog, set(s["done"]))
    return {"action": "empty"} if nxt is None else {"action": "research", "slug": nxt["slug"], "name": nxt.get("name"), "revise": False}


def run(slug, *, send=tg.send, state_path=state.STATE, skipped_path=SKIPPED, specs_dir=SPECS, backlog=None, index=None,
        validate=specmod.validate, preview=specmod.preview) -> str:
    s = state.load(state_path)
    step = next_step(state_path=state_path, backlog=backlog)
    if step["action"] == "wait":
        send(f"Still waiting on your decision for {step['slug']}: reply /ok, /text <change> or /no.")
        return "waiting"
    if step["action"] == "busy":
        return "busy"
    if step["action"] == "empty":
        send("The product backlog is empty. Tell me what to research next.")
        return "empty"
    md, cand = Path(specs_dir) / f"{slug}.md", Path(specs_dir) / f"{slug}.json"
    probs = validate(md, index=index)
    if probs:
        return "invalid"
    why = gate.check(json.loads(cand.read_text()))
    if why:
        skipped = json.loads(Path(skipped_path).read_text()) if Path(skipped_path).exists() else {}
        skipped[slug] = why; Path(skipped_path).write_text(json.dumps(skipped, indent=2))
        s["done"].append(slug); state.save(s, state_path)
        return "skipped"
    s["current"] = {"slug": slug, "status": "proposed", "spec_path": str(md), "notes": []}
    state.save(s, state_path)
    send(preview(md))
    return "proposed"


if __name__ == "__main__":
    index = state.product_count()
    if sys.argv[1] == "next":
        print(json.dumps(next_step()))
    else:
        print(*specmod.validate(SPECS / f"{sys.argv[1]}.md", index=index), sep="\n")
        print(run(sys.argv[1], index=index, send=lambda t: print('\n' + t)))
