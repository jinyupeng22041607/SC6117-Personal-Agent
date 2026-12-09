# SC6117 Module D Time Planner Evaluation

The project planner had zero hard violations in all 30 fixed-seed scenarios and issued warnings in all six scenarios labeled `infeasible`. On the same ten scenarios used for the paired comparison, the project planner had zero hard violations in 10/10 plans and the ChatGPT web baseline in 9/10 plans.

## Method

The baseline sample used scenarios `_00` and `_01` from each of the five categories, selected before scoring. On 9 December 2026, each exported scenario was sent in a fresh ChatGPT web temporary chat with personalization off and the UI in Medium mode. A common instruction asked the model to avoid web search, code execution, and other tools. The response views showed no search or execution indicator. The web UI exposed a reasoning setting. An exact API model identifier was unavailable.

Each schedule was scored by the repository's `check_plan()` through `eval_planner.py`. This uses the same calendar, deadlines, and already completed hours for both groups. The evaluation reports `under_planned` separately in scenarios labeled `infeasible` and excludes those counts from the hard-violation totals. The other 20 scenarios were scored for the project planner only. [Evaluation script](eval_planner.py) · [Constraint checker](../agent/tools/checker.py)

## Paired results

| Category | Scenarios | Planner plans with 0 hard violations | Baseline plans with 0 hard violations | Planner hard / soft | Baseline hard / soft |
|---|---:|---:|---:|---:|---:|
| Normal | 2 | 2/2 | 1/2 | 0 / 0 | 1 / 0 |
| Deadline cluster | 2 | 2/2 | 2/2 | 0 / 0 | 0 / 0 |
| Busy calendar | 2 | 2/2 | 2/2 | 0 / 0 | 0 / 0 |
| Slipped | 2 | 2/2 | 2/2 | 0 / 0 | 0 / 0 |
| Infeasible | 2 | 2/2 | 2/2 | 0 / 11 | 0 / 12 |
| **Total** | **10** | **10/10 (100%)** | **9/10 (90%)** | **0 / 11** | **1 / 12** |

| Violation type | Planner | Baseline | Scoring treatment |
|---|---:|---:|---|
| `under_planned` outside `infeasible` | 0 | 1 | Hard |
| `no_buffer` | 11 | 12 | Soft |
| `under_planned` within `infeasible` | 2 | 3 | Reported separately |

Both groups had zero calendar overlaps, block overlaps, blocks scheduled after deadlines, blocks outside waking hours, overloaded days, and missing exercise sessions in the paired sample. The baseline's hard violation was in `normal_00`, where it omitted `Project report 0`, a two-hour task. The project planner scheduled the full two hours. [Baseline schedule for `normal_00`](baseline_plans/normal_00.json)

## Infeasible scenarios and limits

The project planner issued warnings in both sampled `infeasible` scenarios. In `infeasible_00`, ChatGPT scheduled all requested hours and placed seven blocks inside the 24-hour deadline buffer. In `infeasible_01`, it explicitly reported 11.5 hours of unscheduled work across three tasks. That reply placed its warning object after the schedule blocks in the JSON array. The blocks are saved for scoring, and the warning is preserved separately because the loader expects every scored entry to have start and end times. [Baseline schedule for `infeasible_01`](baseline_plans/infeasible_01.json) · [Original warning object](evidence/module_d/infeasible_01_warning.json)

Across all 30 project-planner scenarios, the checker recorded 38 `no_buffer` instances and 17 expected `under_planned` instances, all in the six `infeasible` scenarios. The paired results describe ten scenarios and one response per scenario. The zero-hard-violation rate is specific to the repository checker and its handling of infeasible cases. [Full planner results](evidence/module_d/planner_ours.csv) · [Baseline results](evidence/module_d/planner_baseline.csv)

## Evidence and reproduction

- [Baseline schedules](baseline_plans/) contain the ten responses' scheduling blocks in response order. Timestamps, block kinds, and task names match the collected answers.
- Run `uv run python eval/eval_planner.py --export` to regenerate all 30 prompts. The scored prompts used the exported text with this prefix: “Do not search the web, execute code, or use any other tools. Answer by reasoning directly.”
- Run `uv run python eval/eval_planner.py --baseline eval/baseline_plans` to reproduce the results. It regenerates both CSVs under `eval/results/` and reports the 20 scenarios outside the baseline sample as missing baseline answers.
