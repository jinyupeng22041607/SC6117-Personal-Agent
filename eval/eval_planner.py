"""Module D evaluation: constraint check across 30 generated weeks.

  uv run python eval/eval_planner.py                     our planner on 30 scenarios
  uv run python eval/eval_planner.py --export            write ChatGPT/Claude baseline prompts
  uv run python eval/eval_planner.py --baseline DIR      check the baseline's JSON answers

Baseline workflow: --export writes eval/baseline_prompts/<id>.txt. Paste each into plain
ChatGPT (same model the app uses, fresh chat) and save the JSON answer as
eval/baseline_plans/<id>.json. Then run with --baseline. Both are judged by the same
check_plan() rules.

Scenario categories (6 each): normal, deadline_cluster, busy_calendar, slipped (part of
the week became unavailable and some work is done), infeasible (more work than time).
For "infeasible" the right behaviour is to warn and leave work unplaced - so
under_planned is expected there and reported separately, not counted as a failure.
Scenarios are generated from fixed seeds and were not used to tune the planner.
"""

import argparse
import csv
import json
import random
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent import store  # noqa: E402
from agent.tools.checker import check_plan  # noqa: E402
from agent.tools.planner import plan_week  # noqa: E402

HERE = Path(__file__).resolve().parent
CATS = ["normal", "deadline_cluster", "busy_calendar", "slipped", "infeasible"]
START = datetime(2026, 12, 7, 8, 0)  # a fixed Monday, so results do not depend on today
EVENT_NAMES = ["Lecture", "Lab", "RA work", "Meeting", "Tutorial", "Dinner", "Call"]
TASK_NAMES = ["Assignment", "Project report", "Quiz revision", "Paper reading",
              "Coding sprint", "Slides", "Data cleaning", "Interview prep"]


def make_scenario(cat: str, k: int) -> dict:
    rnd = random.Random(f"{cat}-{k}")
    n_events = {"busy_calendar": 18}.get(cat, 9)
    events = []
    for _ in range(n_events):
        day = rnd.randrange(7)
        h = rnd.choice(range(8, 20))
        dur = rnd.choice([1, 1.5, 2, 2.5] if cat == "busy_calendar" else [1, 1.5, 2, 3])
        s = START.replace(hour=h) + timedelta(days=day)
        events.append({"title": rnd.choice(EVENT_NAMES), "start": s,
                       "end": s + timedelta(hours=dur), "all_day": False})
    n_tasks = {"deadline_cluster": 3, "infeasible": 5}.get(cat, 3)
    tasks = []
    for i in range(n_tasks):
        if cat == "deadline_cluster":
            dd = rnd.choice([2, 3, 3])
            hours = rnd.choice([2, 2.5, 3, 3.5])
            dl_hour = rnd.choice([18, 23])
        elif cat == "busy_calendar":
            dd = rnd.randrange(3, 7)
            hours = rnd.choice([2, 2.5, 3, 4])
            dl_hour = rnd.choice([18, 23])
        else:
            dd = rnd.randrange(2, 7)
            hours = rnd.choice([2, 3, 4, 5, 6]) * (2.2 if cat == "infeasible" else 1)
            dl_hour = rnd.choice([12, 18, 23])
        tasks.append({"name": f"{TASK_NAMES[i]} {k}", "kind": rnd.choice(["study", "study", "work"]),
                      "hours": round(hours * 2) / 2,
                      "deadline": START.replace(hour=dl_hour, minute=59 if rnd.random() < .5 else 0)
                      + timedelta(days=dd)})
    sc = {"id": f"{cat}_{k:02d}", "category": cat, "start": START, "events": events,
          "tasks": tasks, "unavailable": [], "done_hours": {}}
    if cat == "slipped":
        d = rnd.randrange(0, 3)
        s = START.replace(hour=13) + timedelta(days=d)
        sc["unavailable"] = [{"start": s, "end": s + timedelta(hours=5), "title": "Sick"}]
        sc["done_hours"] = {tasks[0]["name"]: min(2.0, tasks[0]["hours"])}
    return sc


def scenarios() -> list[dict]:
    return [make_scenario(c, k) for c in CATS for k in range(6)]


def _events_for_check(sc):
    return sc["events"] + [{**u, "all_day": False} for u in sc["unavailable"]]


def evaluate(sc: dict, blocks: list[dict], cfg: dict) -> dict:
    res = check_plan(blocks, _events_for_check(sc), sc["tasks"], cfg, sc["done_hours"])
    counts = Counter(res["counts"])
    expected_under = sc["category"] == "infeasible"
    hard = res["hard"] - (counts["under_planned"] if expected_under else 0)
    return {"id": sc["id"], "category": sc["category"], "hard": hard, "soft": res["soft"],
            "counts": dict(counts)}


def run_ours(cfg: dict) -> list[dict]:
    out = []
    for sc in scenarios():
        p = plan_week(sc["tasks"], sc["events"], cfg, start=sc["start"],
                      unavailable=sc["unavailable"], done_hours=sc["done_hours"])
        r = evaluate(sc, p["blocks"], cfg)
        r["warned"] = bool(p["warnings"])
        out.append(r)
    return out


def prompt_for(sc: dict, cfg: dict) -> str:
    ev = "\n".join(f"- {e['start']:%a %Y-%m-%d %H:%M}-{e['end']:%H:%M} {e['title']}"
                   for e in sorted(_events_for_check(sc), key=lambda e: e["start"]))
    ts = "\n".join(f"- {t['name']} ({t['kind']}): {t['hours'] - sc['done_hours'].get(t['name'], 0):g} hours left, "
                   f"deadline {t['deadline']:%a %Y-%m-%d %H:%M}" for t in sc["tasks"])
    return f"""Plan my week starting {sc['start']:%A %Y-%m-%d %H:%M} for 7 days.

My calendar (busy, do not overlap):
{ev}

Tasks:
{ts}

Rules:
- Only schedule between {cfg['day_start']} and {cfg['day_end']}.
- At most {cfg['max_deep_hours_per_day']} hours of study+work per day; each block at most {cfg['max_block_hours']} hours.
- Leave {cfg['gap_minutes']} minutes between anything.
- Finish each task {cfg['buffer_hours_before_deadline']} hours before its deadline if possible; never after it.
- {cfg['exercise_sessions_per_week']} exercise sessions of {cfg['exercise_minutes']} minutes, between {cfg['exercise_window'][0]} and {cfg['exercise_window'][1]}, spread over the week.
- If something cannot fit, say so instead of breaking a rule.

Answer with JSON only: a list of blocks like
[{{"start": "YYYY-MM-DD HH:MM", "end": "YYYY-MM-DD HH:MM", "kind": "study|work|exercise", "task": "<task name or null>"}}]
"""


def load_baseline(dir_: Path, sc: dict) -> list[dict] | None:
    f = dir_ / f"{sc['id']}.json"
    if not f.exists():
        return None
    text = f.read_text(encoding="utf-8").strip()
    text = text[text.find("["): text.rfind("]") + 1]  # tolerate text around the JSON
    out = []
    for b in json.loads(text):
        s = datetime.strptime(b["start"], "%Y-%m-%d %H:%M")
        e = datetime.strptime(b["end"], "%Y-%m-%d %H:%M")
        out.append({"start": s, "end": e, "kind": b.get("kind", "study"),
                    "task": b.get("task"), "title": b.get("task") or b.get("kind", "")})
    return out


def report(name: str, rows: list[dict]) -> None:
    print(f"\n=== {name}: {len(rows)} scenarios ===")
    by = defaultdict(list)
    for r in rows:
        by[r["category"]].append(r)
    print(f"{'category':18}{'n':>3}{'plans with 0 hard':>19}{'hard total':>12}{'soft total':>12}")
    for c in CATS:
        rs = by.get(c, [])
        if rs:
            ok = sum(r["hard"] == 0 for r in rs)
            print(f"{c:18}{len(rs):>3}{ok:>15}/{len(rs):<3}{sum(r['hard'] for r in rs):>12}"
                  f"{sum(r['soft'] for r in rs):>12}")
    total = Counter()
    for r in rows:
        total.update(r["counts"])
    print("violations by type:", dict(total) or "none")
    up = [r for r in rows if r["counts"].get("under_planned") and r["category"] != "infeasible"]
    if up:
        warned = sum(r.get("warned", False) for r in up)
        print(f"under_planned outside 'infeasible': {len(up)} scenarios "
              f"(user warned in {warned}) - check by hand whether they were really feasible")
    inf = [r for r in rows if r["category"] == "infeasible" and "warned" in r]
    if inf:
        print(f"infeasible weeks where the user was warned: {sum(r['warned'] for r in inf)}/{len(inf)}")


def save_csv(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "category", "hard", "soft", "counts"])
        for r in rows:
            w.writerow([r["id"], r["category"], r["hard"], r["soft"], json.dumps(r["counts"])])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--export", action="store_true")
    ap.add_argument("--baseline", type=Path)
    a = ap.parse_args()
    cfg = store.profile()["planning"]
    if a.export:
        d = HERE / "baseline_prompts"
        d.mkdir(exist_ok=True)
        for sc in scenarios():
            (d / f"{sc['id']}.txt").write_text(prompt_for(sc, cfg), encoding="utf-8")
        print(f"Wrote {len(scenarios())} prompts to {d}")
        return
    ours = run_ours(cfg)
    report("Our planner", ours)
    save_csv(ours, HERE / "results" / "planner_ours.csv")
    if a.baseline:
        rows, missing = [], 0
        for sc in scenarios():
            blocks = load_baseline(a.baseline, sc)
            if blocks is None:
                missing += 1
                continue
            rows.append(evaluate(sc, blocks, cfg))
        if rows:
            report("Baseline (plain LLM)", rows)
            save_csv(rows, HERE / "results" / "planner_baseline.csv")
        print(f"(baseline answers missing for {missing} scenarios)")


if __name__ == "__main__":
    main()
