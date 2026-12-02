"""Module C baseline: how many of plain ChatGPT's learning suggestions actually exist?

1. Ask plain ChatGPT: "I'm an intermediate learner who wants to build reliable LLM agents.
   Recommend 10 recent papers, models or tools to learn next, with arXiv ids or links."
2. Paste every id / link it gives, one per line, into eval/data/baseline_refs.txt
3. uv run python eval/check_links.py eval/data/baseline_refs.txt

Do the same with our agent's picks (eval/data/radar_ratings.csv is checked automatically)
and compare: real / made up / could not check.
"""

import csv
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent import evallog  # noqa: E402
from agent.tools.verify import verify_resource  # noqa: E402


def check(refs: list[str], name: str) -> None:
    c = Counter()
    print(f"\n=== {name} ({len(refs)} references) ===")
    for r in refs:
        v = verify_resource(r)
        c[v["status"]] += 1
        print(f"  {v['status']:10} {r}  {v['detail'][:70]}")
    n = max(1, len(refs))
    print(f"  verified {c['verified']}/{n} · made up {c['not_found']}/{n} · unchecked {c['unchecked']}/{n}")


def main() -> None:
    if len(sys.argv) > 1:
        refs = [ln.strip() for ln in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
                if ln.strip() and not ln.startswith("#")]
        check(refs, "Baseline suggestions")
    rows = evallog.read(evallog.RADAR)
    if rows:
        check(sorted({r["link"] for r in rows}), "Our agent's rated picks")
    elif len(sys.argv) == 1:
        print(__doc__)


if __name__ == "__main__":
    main()
