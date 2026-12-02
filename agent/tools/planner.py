"""Module D: time planner. Deterministic - the LLM never does the date arithmetic.

plan_week()  places exercise sessions and study/work blocks around the calendar:
  - only inside the waking window (day_start..day_end); sleep is protected
  - at most max_deep_hours_per_day of study+work per day, blocks of <= max_block_hours
  - a break after every block and around events (gap_minutes, exact on a 15-min grid)
  - earliest-deadline-first, finishing buffer_hours_before_deadline early when possible
  - exercise spread across the week inside the exercise window
replan()     the same, after some blocks were done and some slipped: done hours are
             subtracted, slipped time is treated as unavailable, the rest is re-placed.

Anything that cannot be placed comes back as a warning - never silently dropped.
Time is cut into 15-minute slots so 15-minute breaks do not waste 30-minute chunks.
"""

import math
from datetime import date, datetime, time, timedelta

from agent import store
from agent.tasks import planning_keys, unique_name_keys

SLOT_MIN = 15
SLOTS_PER_HOUR = 60 // SLOT_MIN
SLOT = timedelta(minutes=SLOT_MIN)
DEEP_KINDS = {"study", "work"}


def _t(s: str) -> time:
    return datetime.strptime(s, "%H:%M").time()


def _ceil_slot(dt: datetime) -> datetime:
    dt = dt.replace(second=0, microsecond=0)
    extra = dt.minute % SLOT_MIN
    return dt if extra == 0 else dt + timedelta(minutes=SLOT_MIN - extra)


def _overlaps(a0, a1, b0, b1) -> bool:
    return a0 < b1 and b0 < a1


class Grid:
    """Free 15-minute slots per day."""

    def __init__(self, start: datetime, days: int, cfg: dict, busy: list[tuple]):
        self.free: dict[date, list[datetime]] = {}
        gap = SLOT * math.ceil(cfg.get("gap_minutes", 15) / SLOT_MIN)
        d0 = start.date()
        for i in range(days):
            d = d0 + timedelta(days=i)
            t = datetime.combine(d, _t(cfg["day_start"]))
            end = datetime.combine(d, _t(cfg["day_end"]))
            t = max(t, start)
            slots = []
            while t + SLOT <= end:
                if not any(_overlaps(t, t + SLOT, b0 - gap, b1 + gap) for b0, b1 in busy):
                    slots.append(t)
                t += SLOT
            self.free[d] = slots

    def runs(self, d: date, lo: datetime | None = None, hi: datetime | None = None):
        """Consecutive free runs on day d, clipped to [lo, hi)."""
        run: list[datetime] = []
        for s in self.free.get(d, []):
            if (lo and s < lo) or (hi and s + SLOT > hi):
                continue
            if run and s != run[-1] + SLOT:
                yield run
                run = []
            run.append(s)
        if run:
            yield run

    def take(self, first: datetime, n: int, gap_slots: int) -> None:
        d = first.date()
        lo, hi = first - SLOT * gap_slots, first + SLOT * (n + gap_slots)
        self.free[d] = [s for s in self.free[d] if not (lo <= s < hi)]


def _busy(events: list[dict], extra: list[dict] | None = None) -> list[tuple]:
    out = [(e["start"], e["end"]) for e in events if not e.get("all_day")]
    out += [(b["start"], b["end"]) for b in (extra or [])]
    return out


def plan_week(tasks: list[dict], events: list[dict], cfg: dict | None = None,
              start: datetime | None = None, unavailable: list[dict] | None = None,
              done_hours: dict[str, float] | None = None, exercise_done: int = 0,
              done_deep_by_day: dict[date, float] | None = None) -> dict:
    """Tasks carry a name, optional ID, deadline, hours and kind (study or work).
    Returns {"blocks": [...], "warnings": [...], "start", "end"}."""
    cfg = cfg or store.profile()["planning"]
    start = _ceil_slot(start or store.now())
    days = cfg.get("horizon_days", 7)
    end = datetime.combine(start.date() + timedelta(days=days), time())
    grid = Grid(start, days, cfg, _busy(events, unavailable))
    gap_slots = math.ceil(cfg.get("gap_minutes", 15) / SLOT_MIN)
    blocks, warnings = [], []

    # 1) exercise, spread over the week
    n_ex = max(0, cfg.get("exercise_sessions_per_week", 0) - exercise_done)
    ex_slots = math.ceil(cfg.get("exercise_minutes", 60) / SLOT_MIN)
    w0, w1 = (_t(x) for x in cfg.get("exercise_window", ["17:00", "21:00"]))
    day_list = sorted(grid.free)
    preferred = [round(i * len(day_list) / n_ex) for i in range(n_ex)] if n_ex else []
    used_days: set[int] = set()

    def try_day(i: int) -> bool:
        d = day_list[i]
        lo, hi = datetime.combine(d, w0), datetime.combine(d, w1)
        run = next((r for r in grid.runs(d, lo, hi) if len(r) >= ex_slots), None)
        if not run:
            return False
        s = run[0]
        blocks.append({"start": s, "end": s + SLOT * ex_slots, "kind": "exercise",
                       "task": None, "title": "🏃 Exercise"})
        grid.take(s, ex_slots, gap_slots)
        used_days.add(i)
        return True

    for p in preferred:
        order = sorted(range(len(day_list)), key=lambda i: (abs(i - p), i))
        # first try days not next to another exercise day, then any free day
        rested = [i for i in order if not {i - 1, i, i + 1} & used_days]
        anyday = [i for i in order if i not in used_days]
        for i in rested + anyday:
            if try_day(i):
                break
    if len([b for b in blocks if b["kind"] == "exercise"]) < n_ex:
        warnings.append(f"Only {len([b for b in blocks if b['kind'] == 'exercise'])} of "
                        f"{n_ex} exercise sessions fit in the exercise window this week.")

    # 2) study / work, earliest deadline first
    cap = round(cfg.get("max_deep_hours_per_day", 4) * SLOTS_PER_HOUR)
    max_block = round(cfg.get("max_block_hours", 2) * SLOTS_PER_HOUR)
    buffer = timedelta(hours=cfg.get("buffer_hours_before_deadline", 24))
    done_deep_by_day = dict(done_deep_by_day or {})
    deep_used = {d: round(done_deep_by_day.get(d, 0.0) * SLOTS_PER_HOUR) for d in grid.free}
    keys = planning_keys(tasks)
    name_keys = unique_name_keys(tasks, keys)
    done_hours = {name_keys.get(key, key): hours for key, hours in (done_hours or {}).items()}
    for task_key, t in sorted(zip(keys, tasks), key=lambda pair: pair[1]["deadline"]):
        need = math.ceil(max(0.0, t["hours"] - done_hours.get(task_key, 0.0)) * SLOTS_PER_HOUR)
        if need == 0:
            continue
        if t["deadline"] <= start:
            warnings.append(f"“{t['name']}”: deadline has already passed - not planned.")
            continue
        buffer_cut = t["deadline"] - buffer
        too_close = buffer_cut <= start
        target = t["deadline"] if too_close else buffer_cut
        if too_close:
            warnings.append(f"“{t['name']}”: deadline is too close for a "
                            f"{cfg.get('buffer_hours_before_deadline', 24)}h buffer; "
                            "planning right up to the deadline.")

        # Pass 1 prefers >= 1h chunks before buffer; Pass 2 allows >= 15m chunks up to deadline
        for min_chunk, pass_target in ((SLOTS_PER_HOUR, target), (1, t["deadline"])):
            for d in sorted(grid.free):
                if need == 0:
                    break
                for run in list(grid.runs(d, hi=pass_target)):
                    room = cap - deep_used[d]
                    if need == 0 or room <= 0:
                        break
                    n = min(len(run), max_block, need, room)
                    if n < min(min_chunk, need):
                        continue
                    s = run[0]
                    blocks.append({"start": s, "end": s + SLOT * n,
                                   "kind": t.get("kind", "study"), "task": t["name"],
                                   "task_id": task_key,
                                   "title": f"{'📚' if t.get('kind', 'study') == 'study' else '💼'} {t['name']}"})
                    grid.take(s, n, gap_slots)
                    deep_used[d] += n
                    need -= n
            if need == 0:
                break

        used_buffer = (not too_close and any(
            b.get("task_id") == task_key and b["end"] > buffer_cut for b in blocks))
        if used_buffer:
            warnings.append(f"“{t['name']}”: fits only by using the buffer before the deadline.")
        if need:
            warnings.append(f"“{t['name']}”: {need / SLOTS_PER_HOUR:g}h could not be placed before the "
                            "deadline (calendar full or daily deep-work cap reached). "
                            "Consider asking for an extension or dropping something.")

    blocks.sort(key=lambda b: b["start"])
    for i, b in enumerate(blocks):
        b["id"] = f"b{i:02d}"
    return {"blocks": blocks, "warnings": warnings, "start": start, "end": end,
            "done_hours": done_hours, "exercise_done": exercise_done,
            "done_deep_by_day": done_deep_by_day,
            "unavailable": unavailable or []}


def replan(tasks: list[dict], events: list[dict], old_plan: dict,
           done_ids: list[str], slipped_ids: list[str], cfg: dict | None = None,
           start: datetime | None = None) -> dict:
    """done_ids: blocks the user finished. slipped_ids: blocks that did not happen and whose
    time is no longer available (e.g. got sick that afternoon). Progress from earlier
    re-plans (old_plan["done_hours"], ["exercise_done"], ["done_deep_by_day"], ["unavailable"]) is kept."""
    done_set = set(done_ids)
    slip_set = set(slipped_ids) - done_set
    done = dict(old_plan.get("done_hours") or {})
    name_keys = unique_name_keys(tasks, planning_keys(tasks))
    done_deep = dict(old_plan.get("done_deep_by_day") or {})
    ex_done = old_plan.get("exercise_done", 0)
    for b in old_plan["blocks"]:
        if b["id"] in done_set:
            dur_h = (b["end"] - b["start"]).total_seconds() / 3600
            key = b.get("task_id") or name_keys.get(b.get("task"))
            if key:
                # Older in-memory plans may store progress under the task's unique name.
                ran_hours = done.pop(b["task"], 0) if key != b["task"] else 0
                done[key] = done.get(key, 0) + ran_hours + dur_h
            if b.get("kind") in DEEP_KINDS:
                day = b["start"].date()
                done_deep[day] = done_deep.get(day, 0.0) + dur_h
            elif b["kind"] == "exercise":
                ex_done += 1
    unavailable = list(old_plan.get("unavailable") or [])
    unavailable += [b for b in old_plan["blocks"] if b["id"] in slip_set]
    return plan_week(tasks, events, cfg, start, unavailable=unavailable, done_hours=done,
                     exercise_done=ex_done, done_deep_by_day=done_deep)
