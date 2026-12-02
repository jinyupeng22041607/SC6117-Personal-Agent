"""Scheduled run: write today's morning brief to output/brief_YYYY-MM-DD.md.

Run by hand:   uv run python scripts/run_brief.py [--offline]
Every morning (macOS / Linux crontab -e):
    30 7 * * * cd /path/to/personal-agent && /path/to/uv run python scripts/run_brief.py
Windows: Task Scheduler, action "uv", arguments "run python scripts/run_brief.py",
start in = the project folder.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent import store  # noqa: E402
from agent.brief import build_brief, to_markdown  # noqa: E402


def main() -> None:
    offline = "--offline" in sys.argv
    b = build_brief(offline=offline)
    md = to_markdown(b)
    out = store.OUTPUT / f"brief_{b['generated_at']:%Y-%m-%d}.md"
    out.write_text(md, encoding="utf-8")
    print(md)
    print(f"\nSaved to {out}")
    for e in b["news"]["errors"] + b["radar"]["errors"]:
        print(f"[warn] {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
