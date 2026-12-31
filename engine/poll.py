"""Poll Telegram for /ok /no /text and record them in state. Runs in a GitHub Action: no Claude, no cost."""
import copy

from engine import state as st
from engine import tg


def empty_text(update: dict, *, chat=None) -> bool:
    m = update.get("message") or {}
    return str(m.get("chat", {}).get("id")) == str(chat or tg._env("TG_CHAT_ID")) and (m.get("text") or "").strip().lower().split("@")[0] == "/text"


def apply(state: dict, decisions: list) -> tuple[dict, list[str]]:
    s, msgs = copy.deepcopy(state), []
    for d in decisions:
        if d.update_id <= s["last_update_id"]:
            continue
        s["last_update_id"] = d.update_id
        cur = s["current"]
        pending = cur is not None and cur["status"] == "proposed"
        if d.kind == "ok":
            if pending:
                cur["status"] = "approved"
                msgs.append(f"Approved {cur['slug']}. Wake the Mac and tell Claude: build the next product.")
            else:
                msgs.append("Nothing to approve right now.")
        elif d.kind == "no":
            if pending:
                s["done"].append(cur["slug"]); s["current"] = None
                msgs.append(f"{cur['slug']} rejected. The next candidate comes next Monday.")
            else:
                msgs.append("Nothing to reject right now.")
        elif d.kind == "text":
            if pending:
                cur["notes"].append(d.text); cur["revise"] = True
                msgs.append(f"Note saved for {cur['slug']}: a revised spec is needed.")
            else:
                msgs.append("No spec is waiting for notes.")
    return s, msgs


def decide(kind: str, text: str = "", state_path=st.STATE) -> str:
    """Logan's sign-off from inside the Claude Code session (no Telegram): ok | no | text <words>."""
    if kind == "text" and not text.strip():
        return "/text needs words after it."
    s = st.load(state_path)
    s, msgs = apply(s, [tg.Decision(s["last_update_id"] + 1, kind, text.strip())])
    st.save(s, state_path)
    return " ".join(msgs)


def main() -> None:
    s = st.load()
    ups = tg.updates(s["last_update_id"] + 1)
    decisions = [d for d in (tg.parse(u) for u in ups) if d]
    s, msgs = apply(s, decisions)
    msgs += ["/text needs words after it, e.g. /text add a debt tab." for u in ups if empty_text(u)]
    if ups:
        s["last_update_id"] = max(s["last_update_id"], max(u["update_id"] for u in ups))
    st.save(s)
    for m in msgs:
        tg.send(m)


if __name__ == "__main__":
    import sys
    if sys.argv[1:2] == ["decide"]:
        print(decide(sys.argv[2], " ".join(sys.argv[3:])))
    else:
        main()
