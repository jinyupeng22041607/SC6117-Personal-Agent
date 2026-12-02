"""Summaries for modules B and C from the ratings saved in the app.

  uv run python eval/report_bc.py
"""

import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent import evallog  # noqa: E402


def main() -> None:
    rows = evallog.read(evallog.DIGEST)
    print("=== Module B: blind daily rating (ours vs generic newest-5 digest) ===")
    if not rows:
        print("no ratings yet")
    else:
        per_day = defaultdict(dict)
        for r in rows:
            per_day[r["date"]][r["arm"]] = r
        print(f"{'date':12}{'ours':>6}{'base':>6}{'useful ours':>13}{'useful base':>13}  missed")
        wins = ties = 0
        for d in sorted(per_day):
            o, b = per_day[d].get("ours"), per_day[d].get("baseline")
            if not (o and b):
                continue
            ro, rb = int(o["rating_1to5"]), int(b["rating_1to5"])
            wins += ro > rb
            ties += ro == rb
            print(f"{d:12}{ro:>6}{rb:>6}{o['useful_items']:>9}/{o['items_shown']:<3}"
                  f"{b['useful_items']:>9}/{b['items_shown']:<3}  {o['missed_stories'][:40]}")
        days = len([d for d in per_day if len(per_day[d]) == 2])
        ours = [int(r["rating_1to5"]) for r in rows if r["arm"] == "ours"]
        base = [int(r["rating_1to5"]) for r in rows if r["arm"] == "baseline"]
        print(f"days: {days} (need >= 5) · mean ours {mean(ours):.2f} vs baseline {mean(base):.2f}"
              f" · ours better on {wins} days, tie {ties}")
        missed = [r["missed_stories"] for r in rows if r["arm"] == "ours" and r["missed_stories"]]
        print(f"days with a reported missed story: {len(missed)}")

    rows = evallog.read(evallog.RADAR)
    print("\n=== Module C: learning picks ===")
    if not rows:
        print("no ratings yet")
        return
    n = len(rows)
    rel = sum(int(r["relevant"]) for r in rows)
    new = sum(int(r["new_to_me"]) for r in rows)
    both = sum(int(r["relevant"]) and int(r["new_to_me"]) for r in rows)
    ver = sum(r["verify_status"] == "verified" for r in rows)
    print(f"{n} picks rated · relevant {rel}/{n} · new {new}/{n} · relevant AND new {both}/{n}"
          f" · verified to exist {ver}/{n}")


if __name__ == "__main__":
    main()
