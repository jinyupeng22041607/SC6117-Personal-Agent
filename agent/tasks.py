"""The user's to-do list with deadlines (input to the planner).

Stored in data/state/tasks.json with absolute deadlines. On first run it is created
from data/sample/tasks.json, whose deadlines are relative to today so the demo always
looks current. Edit tasks in the app's "Week plan" tab.
"""

from collections import Counter
from datetime import datetime, timedelta
from uuid import uuid4

from agent import store

FILE = store.STATE / "tasks.json"
FMT = "%Y-%m-%d %H:%M"


def load() -> list[dict]:
    rows = store.load_json(FILE)
    if rows is None:
        today = store.now().date()
        rows = []
        for r in store.load_json(store.SAMPLE / "tasks.json", []):
            d = today + timedelta(days=r["deadline_days"])
            rows.append({"id": uuid4().hex, "name": r["name"], "kind": r["kind"], "hours": r["hours"],
                         "deadline": f"{d} {r['deadline_time']}"})
        store.save_json(FILE, rows)
    return [
        {**row, "id": row.get("id") or f"legacy-{index}",
         "hours": float(row["hours"]), "deadline": datetime.strptime(row["deadline"], FMT)}
        for index, row in enumerate(rows)
    ]


def save(tasks: list[dict]) -> None:
    rows = []
    used = set()
    for task in tasks:
        task_id = task.get("id")
        if not isinstance(task_id, str) or not task_id or task_id in used:
            task_id = uuid4().hex
        used.add(task_id)
        deadline = task["deadline"]
        rows.append({**task, "id": task_id, "deadline": deadline.strftime(FMT)
                     if isinstance(deadline, datetime) else deadline})
    store.save_json(FILE, rows)


def planning_keys(tasks: list[dict]) -> list[str]:
    """Use stored IDs for app tasks and retain name-based references in older evaluations."""
    names = Counter(task["name"] for task in tasks)
    return [
        task.get("id") or (task["name"] if names[task["name"]] == 1 else f"legacy:{index}")
        for index, task in enumerate(tasks)
    ]


def unique_name_keys(tasks: list[dict], keys: list[str]) -> dict[str, str]:
    names = Counter(task["name"] for task in tasks)
    return {
        task["name"]: key
        for task, key in zip(tasks, keys)
        if names[task["name"]] == 1
    }


def reset() -> None:
    FILE.unlink(missing_ok=True)
