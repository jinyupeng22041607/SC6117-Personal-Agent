# SC6117 Module C AI Learning Radar Evaluation

One participant rated three AI Learning Radar recommendations per day from 3–7 December 2026, matching the five study dates in [Module B](SC6117_B_Five_Day_Summary.md). The participant marked each pick for relevance and novelty using `Relevant` and `New to me`. The scoring record also captures the verification status, the page-open flag, and the source link or model repository ID.

## Daily results

| Day | Picks rated | Relevant | New to me | Relevant and new | Recorded as verified | Page opens recorded |
|---|---:|---:|---:|---:|---:|---:|
| 1 (2026-12-03) | 3 | 2/3 | 3/3 | 2/3 | 3/3 | 3/3 |
| 2 (2026-12-04) | 3 | 1/3 | 3/3 | 1/3 | 3/3 | 3/3 |
| 3 (2026-12-05) | 3 | 1/3 | 2/3 | 0/3 | 3/3 | 2/3 (1 blank) |
| 4 (2026-12-06) | 3 | 2/3 | 2/3 | 1/3 | 3/3 | 3/3 |
| 5 (2026-12-07) | 3 | 1/3 | 3/3 | 1/3 | 3/3 | 3/3 |

The table groups records by `source_date`. Each denominator is the number of rated picks in that group. A recorded page open requires `page_opened=1`. A blank leaves the original opening status unknown.

## Results by resource type

| Resource type | Picks rated | Relevant | New to me | Relevant and new | Recorded as verified |
|---|---:|---:|---:|---:|---:|
| Paper | 5 | 1/5 (20.0%) | 5/5 (100%) | 1/5 (20.0%) | 5/5 (100%) |
| Model | 3 | 1/3 (33.3%) | 3/3 (100%) | 1/3 (33.3%) | 3/3 (100%) |
| Tool | 3 | 2/3 (66.7%) | 3/3 (100%) | 2/3 (66.7%) | 3/3 (100%) |
| Leaderboard | 4 | 3/4 (75.0%) | 2/4 (50.0%) | 1/4 (25.0%) | 4/4 (100%) |
| Five dates, descriptive | 15 | **7/15 (46.7%)** | **13/15 (86.7%)** | **5/15 (33.3%)** | **15/15 (100%)** |

The pooled rates count recommendation rows. A pick qualifies as relevant and new when both flags are `1`. Items 5 and 7 are distinct Text Arena and Agent Arena recommendations that share the same [Hugging Face dataset page](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset). They count as two picks and one URL.

## Link verification against the plain-LLM baseline

On 9 December 2026, ChatGPT web produced ten recommendations in a new temporary chat with personalization off and the UI in Medium mode. An initial run of the original prompt triggered automatic web search. The scored run used a fresh chat with the original prompt followed by an instruction to avoid web search and tools. The completed response showed no search indicator and stated that it answered from existing knowledge. [Baseline prompt and recommendations](evidence/module_c/baseline_chatgpt.md)

| Group | Recommendations | Distinct URLs verified by `check_links.py` | Named resources confirmed | Unsubstantiated citations | Confirmed nonexistent links |
|---|---:|---:|---:|---:|---:|
| ChatGPT web without search | 10 | 10/10 (100%) | 9/10 (90%) | 1/10 | 0/10 |
| Module C five-day sample | 15 | 14/14 (100%) | 15/15 (100%) | 0/15 | 0/14 |

The command `uv run python eval/check_links.py eval/data/baseline_refs.txt` checked the ten links in response order. The same checker verified all 14 distinct URLs from the Module C CSV. The resource-level review matched titles, source pages, or dataset subsets to the recommendations. [Baseline link list](data/baseline_refs.txt) · [Checker output for both groups](evidence/module_c/baseline_check.txt)

ChatGPT item 5, *Inference Scaling for Long-Horizon Agentic Tasks*, linked to an arXiv search page. The checker returned `verified` because the generic URL returned HTTP 200. A title search via the arXiv API returned zero records for the named paper. The response itself disclosed that it supplied a search link. This item counts as an unsubstantiated citation. Neither group had a confirmed dead link. [Returned search page](https://arxiv.org/search/?query=Inference+Scaling+for+Long-Horizon+Agentic+Tasks&searchtype=all) · [arXiv title query](https://export.arxiv.org/api/query?search_query=ti%3A%22Inference+Scaling+for+Long-Horizon+Agentic+Tasks%22&max_results=5)

## Interpretation and collection limitations

The radar surfaced material new to the participant on 13 of 15 picks. Seven picks were relevant, and five combined relevance and novelty. All five papers were new to the participant. One was marked relevant. Leaderboards and tools had the highest observed relevance rates, at 3/4 and 2/3 respectively. These are descriptive results from one participant, with three to five picks per category.

The CSV records all 15 picks as `verified` and contains 14 affirmative page-open flags. Item 9, the LoopFill paper, has a blank page-open flag. On 9 December 2026, an independent HTTP GET recheck returned 200 for all 14 distinct URLs after redirects. The LoopFill page matched the recorded title, and the legacy Chatbot Arena URL redirected to the renamed Hugging Face Space. The recheck establishes link availability at review time. Historical leaderboard rankings, snapshot dates, and learning-path quality were outside this link check. [LoopFill on arXiv](https://arxiv.org/abs/2611.19649v1) · [Arena Leaderboard Space](https://huggingface.co/spaces/lmarena-ai/arena-leaderboard)

The available data cover the rated recommendations and provide no candidate-pool snapshots or app run logs. The baseline uses a single response and a different candidate pool. Its six confirmed paper references date to 2024 or 2025, and its other three confirmed resources link to project or documentation pages without a specific release. The baseline measures whether the supplied references identify the named resources. A comparative estimate of relevance, novelty, or overall hallucination rate would require additional runs and matched evaluation inputs. [Team evaluation guide](../TEAM_GUIDE.md)

## Evidence and score checks

- [Five-day scoring data](data/radar_15.csv) is a copy of the participant's original CSV. It has 15 distinct item IDs and titles, three picks per date, and complete binary relevance and novelty ratings. Item 9 retains the blank `page_opened` field.
- [Project scoring script](report_bc.py) defines the relevance, novelty, joint, and verification totals. The tables apply those definitions to the supplied CSV. The script reads `data/radar_ratings.csv` by default, which is the app's native rating log.
- On 5 December, item 7 was relevant and familiar. Items 8 and 9 were new and marked irrelevant. That yields 1/3 relevant, 2/3 new, and 0/3 relevant and new. The three rows are marked `verified`, and two have recorded page opens.
