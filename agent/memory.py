"""Remembers what the user opens, likes and skips, and turns that into word weights.

Every click is appended to data/state/feedback.jsonl (also handy as evaluation evidence).
learned_weights() replays the log per module: words in opened/liked titles go up,
skipped/disliked go down. Simple and explainable - the ranker shows
"you usually open stories like this".
"""

from datetime import datetime

from agent import store

FEEDBACK = store.STATE / "feedback.jsonl"
DELTA = {"open": 0.3, "like": 0.5, "skip": -0.15, "dislike": -0.5}
CLIP = 2.0


def record(action: str, item: dict, module: str = "news") -> None:
    store.append_jsonl(FEEDBACK, {"time": datetime.now().isoformat(timespec="seconds"),
                                  "module": module, "action": action,
                                  "id": item.get("id"), "title": item.get("title", "")})


def learned_weights(module: str | None = "news") -> dict[str, float]:
    from agent.tools.digest import tokens  # local import avoids a cycle
    w: dict[str, float] = {}
    for ev in store.read_jsonl(FEEDBACK):
        if module is not None and ev.get("module", "news") != module:
            continue
        d = DELTA.get(ev.get("action", ""), 0.0)
        for t in tokens(ev.get("title", "")):
            w[t] = max(-CLIP, min(CLIP, w.get(t, 0.0) + d))
    return w


def history(module: str | None = None) -> list[dict]:
    rows = store.read_jsonl(FEEDBACK)
    return [r for r in rows if module is None or r.get("module") == module]
