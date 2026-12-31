"""Build the approved spec on the Mac. Logan wakes the Mac and tells Claude: "build the next product".
`python -m engine.build_next` pulls main, marks the spec building and prints the playbook for Claude to follow."""
import subprocess
from pathlib import Path

from engine import state

PLAYBOOK = Path(__file__).resolve().parent / "BUILD_PLAYBOOK.md"


class NothingApproved(Exception):
    pass


def ready(state_path=state.STATE):
    cur = state.load(state_path)["current"]
    return cur if cur and cur["status"] == "approved" else None


def start(state_path=state.STATE) -> dict:
    s = state.load(state_path)
    cur = s["current"]
    if not cur or cur["status"] not in ("approved", "building"):
        raise NothingApproved("no approved spec: ask Logan to /ok one on Telegram")
    cur["status"] = "building"
    state.save(s, state_path)
    return cur


def finish(slug: str, state_path=state.STATE) -> None:
    s = state.load(state_path)
    if s["current"] and s["current"]["slug"] == slug:
        s["done"].append(slug); s["current"] = None
        state.save(s, state_path)


if __name__ == "__main__":
    import sys
    if sys.argv[1:2] == ["finish"]:
        finish(sys.argv[2]); raise SystemExit(print("marked done:", sys.argv[2]))
    subprocess.run(["git", "pull", "--ff-only"], check=False)
    cur = start()
    print(f"BUILDING {cur['slug']} (spec: {cur.get('spec_path')}); notes from Logan: {cur.get('notes') or 'none'}\n")
    print(PLAYBOOK.read_text())
