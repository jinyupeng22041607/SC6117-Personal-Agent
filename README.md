# Personal Agent — morning brief (SC6117 Capstone, Track 1)

One assistant that gives you a morning brief: **what changed since yesterday** (B: news &
social digest), **what to learn next in AI** (C: learning radar) and **when this week to fit
in study, work and exercise** (D: time planner). It reads your calendar, never changes
anything without your yes, and runs offline on sample data so the demo never breaks.

## Run it

```bash
uv sync                                  # first time; creates .venv and uv.lock
cp .env.example .env                     # optional: OpenAI key, calendar iCal URL, Reddit/YouTube keys
uv run streamlit run app.py              # the app
uv run python scripts/run_brief.py       # the scheduled brief -> output/brief_<date>.md
```

The app opens with **Offline demo data** enabled for a quick local preview. Turn it off to
fetch live sources in the background while the current brief and week plan stay usable.
Select **Refresh brief** to try a live refresh again. Feed failures can fall back to sample
data, and each view shows its source. For an offline scheduled brief, use `--offline`.

Schedule the brief every morning (macOS/Linux, `crontab -e`):
```
30 7 * * * cd /path/to/personal-agent && /path/to/uv run python scripts/run_brief.py
```

## What it does

| Tab | Module | What you can do |
|---|---|---|
| ☀️ Brief | all | One screen: today's events, deadlines in 3 days, today's plan, top 3 stories, 1 thing to learn |
| 📰 News | B | Deduplicated, ranked digest across RSS, Reddit, newsletters & YouTube; 📖 Open / 👍 / ⏭️ Skip / 👎 teaches the ranker live; daily blind rating form |
| 🧠 Learn | C | Papers (arXiv + HF Papers), open models (HF Hub), tools (GitHub Releases) & SOTA leaderboards (LMArena / Open LLM Leaderboard), each checked to exist; 3-step learning path; relevant/new rating |
| 📅 Week plan | D | Edit tasks, see the week, constraint check, re-plan after slips, export `.ics` after confirming |
| 💬 Ask | all | LangChain agent over the same tools; can only *propose* tasks, you confirm |
| 📊 Evaluation | B C D | Ratings collected so far and how to run the evaluation scripts |

## Architecture (one job per box)

```
 wakes up every morning ──► collects new stories, papers, models & SOTA ──► merges duplicates, finds what's new
         │                                                                            │
         ▼                                                                            ▼
 reads your calendar & tasks ──► plans your week (code, not LLM) ─────────► checks the plan against your rules
                                                                                      │
 remembers what you open/skip ◄──────────────── brief on one screen ◄─────────────────┘
                                                (asks before changing anything)
```

## Tools

| Tool | Input | Output | Purpose | Does NOT | Failure mode |
|---|---|---|---|---|---|
| `read_calendar` | days | events | Read-only calendar (iCal URL / .ics / sample; handles WEEKLY RRULE, EXDATE, CANCELLED) | write to the calendar | monthly/yearly RRULEs read as one event; all-day events don't block time |
| `fetch_feeds` | feed list | stories | Official RSS/Atom + Reddit OAuth API + YouTube official Atom/API v3 descriptions & local/OAuth transcripts | scrape HTML against site ToS | feed down → cached copy or sample data + warning; YT third-party captions require local `.vtt/.srt` |
| `dedupe` / `diff_since_last` | stories | clusters tagged new / follow-up | same story from many sources counts once | understand deep semantics (title words only) | heavily reworded titles not merged (Jaccard < 0.5) |
| `rank` | clusters, profile, feedback | score + reasons | personal order from interests + open/like/skip/dislike weights | use an LLM | cold start: relies on profile interests until you interact |
| `search_ai_updates` | categories | papers, models, tools, leaderboards | arXiv API + HF daily papers + HF Hub models + GitHub releases + LMArena/Open LLM top-5 SOTA rankings | scrape unofficial sites | API down → curated sample of real resources |
| `verify_resource` | arXiv id / HF model or space / URL | verified / not_found / unchecked | nothing made-up reaches the user | judge scientific quality | offline → "unchecked", shown grey |
| `plan_week` / `replan` | tasks, events, rules | blocks + warnings | deterministic 15-min EDF planner | let the LLM do dates | greedy: not globally optimal; fills early slots first |
| `check_plan` | any plan | violations | same rules (incl. waking hours, deep-work cap, deadlines, exercise, breaks) for ours and the baseline | fix the plan | only checks the rules listed below |

Rules (edit in `data/profile.json` → `planning`): waking window, max deep-work hours/day, max
block length, breaks, buffer before deadlines, exercise sessions per week and their window.

## Evaluation

```bash
uv run python eval/eval_planner.py              # D: 30 fixed-seed weeks, our planner
uv run python eval/eval_planner.py --export     # D: prompts for plain ChatGPT (baseline)
uv run python eval/eval_planner.py --baseline eval/baseline_plans
uv run python eval/report_bc.py                 # B + C: ratings saved from the app
uv run python eval/check_links.py eval/data/baseline_refs.txt   # C: are ChatGPT's picks real?
```

- **B**: rate both digests in the News tab every day for ≥ 5 days (blind; order flips by date).
  The [five-day Module B evaluation](eval/SC6117_B_Five_Day_Summary.md) includes the paired ratings,
  collection methods, and saved digests.
- **C**: rate each pick "relevant" / "new to me"; compare made-up links vs plain ChatGPT.
- **D**: violations by type and by category (normal, deadline cluster, busy calendar,
  slipped, infeasible). In infeasible weeks the right answer is a warning, not a broken rule.

Run the regression tests with `uv run python -m unittest discover -s tests -v`.

## Project layout

```
app.py                 Streamlit UI
agent/brief.py         puts B + C + D into the morning brief
agent/tools/           calendar, feeds, digest (B), radar + verify (C), planner + checker (D)
agent/memory.py        open/like/skip/dislike feedback → per-module ranking weights
agent/chat_agent.py    LangChain create_agent for the Ask tab
data/profile.json      the user: interests, level, feeds, planning rules
data/sample/           offline demo data (news stories are made up; AI resources are real)
eval/                  evaluation scripts; ratings land in eval/data/
```
