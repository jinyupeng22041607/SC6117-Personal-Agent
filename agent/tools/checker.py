"""check_plan: independent constraint check for any plan - ours or a baseline's.

Used twice: in the app (the user sees "0 problems" or the list), and in
eval/eval_planner.py to count violations across many scenarios, so our planner and
plain ChatGPT are judged by exactly the same rules.

Hard violations: overlap_event, overlap_block, after_deadline, outside_hours,
                 overloaded_day, under_planned, exercise_skipped
Soft violations: no_buffer, exercise_outside_window, block_too_long, insufficient_gap
"""

from collections import defaultdict
from datetime import datetime, timedelta

from agent.tasks import planning_keys, unique_name_keys

HARD = {"overlap_event", "overlap_block", "after_deadline", "outside_hours",
        "overloaded_day", "under_planned", "exercise_skipped"}


def _t(s):
    return datetime.strptime(s, "%H:%M").time()


def _hours(b) -> float:
    return (b["end"] - b["start"]).total_seconds() / 3600


def check_plan(blocks: list[dict], events: list[dict], tasks: list[dict], cfg: dict,
               done_hours: dict[str, float] | None = None, exercise_done: int = 0,
               done_deep_by_day: dict | None = None) -> dict:
    v: list[dict] = []
    add = lambda kind, detail, when=None: v.append(
        {"type": kind, "severity": "hard" if kind in HARD else "soft", "detail": detail,
         "day": when.strftime("%a %d %b") if when else ""})
    keys = planning_keys(tasks)
    name_keys = unique_name_keys(tasks, keys)
    deadlines = {key: task["deadline"] for key, task in zip(keys, tasks)}
    planned = defaultdict(float)
    buffer = timedelta(hours=cfg.get("buffer_hours_before_deadline", 24))
    gap = timedelta(minutes=cfg.get("gap_minutes", 15))
    day_start, day_end = _t(cfg["day_start"]), _t(cfg["day_end"])
    w0, w1 = (_t(x) for x in cfg.get("exercise_window", ["00:00", "23:59"]))

    for b in blocks:
        if b["end"] <= b["start"]:
            add("overlap_block", f"{b['title']} has no duration", b["start"])
            continue
        if (b["start"].time() < day_start or b["end"].date() != b["start"].date()
                or b["end"].time() > day_end):
            add("outside_hours", f"{b['title']} {b['start']:%H:%M}-{b['end']:%H:%M} "
                                 "is outside waking hours", b["start"])
        for e in events:
            if e.get("all_day"):
                continue
            if b["start"] < e["end"] and e["start"] < b["end"]:
                add("overlap_event", f"{b['title']} clashes with “{e['title']}”", b["start"])
            elif (b["start"].date() == e["start"].date()
                  and b["start"] < e["end"] + gap and e["start"] < b["end"] + gap):
                add("insufficient_gap",
                    f"{b['title']} has <{cfg.get('gap_minutes', 15)}m break around “{e['title']}”",
                    b["start"])
        task_key = b.get("task_id") or name_keys.get(b.get("task"))
        if task_key in deadlines:
            planned[task_key] += _hours(b)
            dl = deadlines[task_key]
            if dl and b["end"] > dl:
                add("after_deadline", f"{b['title']} ends after its deadline "
                                      f"({dl:%a %H:%M})", b["start"])
            elif dl and b["end"] > dl - buffer:
                add("no_buffer", f"{b['title']} is inside the "
                                 f"{cfg.get('buffer_hours_before_deadline', 24)}h buffer", b["start"])
            if _hours(b) > cfg.get("max_block_hours", 2) + 1e-9:
                add("block_too_long", f"{b['title']} is {_hours(b):g}h without a break", b["start"])
        if b["kind"] == "exercise" and not (w0 <= b["start"].time() and b["end"].time() <= w1):
            add("exercise_outside_window", f"exercise at {b['start']:%H:%M}", b["start"])

    sb = sorted(blocks, key=lambda b: b["start"])
    for a, b in zip(sb, sb[1:]):
        if b["start"] < a["end"]:
            add("overlap_block", f"{a['title']} overlaps {b['title']}", b["start"])
        elif a["end"].date() == b["start"].date() and b["start"] < a["end"] + gap:
            add("insufficient_gap",
                f"{a['title']} and {b['title']} have <{cfg.get('gap_minutes', 15)}m break",
                b["start"])

    deep = defaultdict(float)
    for d, h in (done_deep_by_day or {}).items():
        deep[d] += h
    for b in blocks:
        if b["kind"] in ("study", "work"):
            deep[b["start"].date()] += _hours(b)
    for d, h in deep.items():
        if h > cfg.get("max_deep_hours_per_day", 4) + 1e-9:
            add("overloaded_day", f"{h:g}h of deep work (cap {cfg['max_deep_hours_per_day']}h)",
                datetime.combine(d, day_start))

    done_hours = {name_keys.get(key, key): hours for key, hours in (done_hours or {}).items()}
    for key, task in zip(keys, tasks):
        need = task["hours"] - done_hours.get(key, 0.0)
        if planned[key] + 1e-9 < need:
            add("under_planned", f"“{task['name']}” has {planned[key]:g}h of {need:g}h planned")

    target = cfg.get("exercise_sessions_per_week", 0) - exercise_done
    got = sum(b["kind"] == "exercise" for b in blocks)
    if got < target:
        add("exercise_skipped", f"{got} of {target} exercise sessions planned")

    counts = defaultdict(int)
    for x in v:
        counts[x["type"]] += 1
    return {"violations": v, "counts": dict(counts),
            "hard": sum(x["severity"] == "hard" for x in v),
            "soft": sum(x["severity"] == "soft" for x in v)}
