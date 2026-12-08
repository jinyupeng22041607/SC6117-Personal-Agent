# SC6117 Module B News Digest Evaluation

One participant rated two anonymized five-item digests for each study date from 3–7 December 2026 (Singapore time). The personalized ranking and newest-five baseline used the same candidate pool for each pair. The participant gave an overall usefulness score from 1 to 5, marked useful items, and could report important stories missing from both lists.

## Daily results

| Day | Collection | Candidates | Personalized score | Baseline score | Personalized useful items | Baseline useful items | Reported omissions |
|---|---|---:|---:|---:|---:|---:|---:|
| 1 (2026-12-03) | Project RSS | 34 | 4 | 3 | 3/5 | 2/5 | 0 |
| 2 (2026-12-04) | Project RSS | 48 | 4 | 5 | 3/5 | 3/5 | 0 |
| 3 (2026-12-05) | Public archive | 21 | 4 | 3 | 2/5 | 1/5 | 0 |
| 4 (2026-12-06) | Public archive preview | 79 (reported) | 4 | 3 | 2/5 | 1/5 | 0 |
| 5 (2026-12-07) | Browser-assisted live RSS/Atom | 26 | 4 | 3 | 2/5 | 1/5 | 0 |

The table includes one pair per date. For 7 December it uses the requested retest from original feeds. An earlier archive session on the same date used 63 candidates and returned 4/5 versus 3/5, with 3/5 versus 2/5 useful items. That session is retained in its own checkpoint.

## Results by collection method

| Collection | Paired days | Personalized mean | Baseline mean | Personalized useful items | Baseline useful items | Personalized wins / ties / losses |
|---|---:|---:|---:|---:|---:|---:|
| Project RSS | 2 | 4.00/5 | 4.00/5 | 6/10 (60%) | 5/10 (50%) | 1 / 0 / 1 |
| Browser-assisted live RSS/Atom | 1 | 4.00/5 | 3.00/5 | 2/5 (40%) | 1/5 (20%) | 1 / 0 / 0 |
| Public archive | 2 | 4.00/5 | 3.00/5 | 4/10 (40%) | 2/10 (20%) | 2 / 0 / 0 |
| Five dates, descriptive | 5 | 4.00/5 | 3.40/5 | 12/25 (48%) | 8/25 (32%) | 4 / 0 / 1 |

Overall scores are averaged by day. The useful-item rate counts each appearance of a story. A win means the personalized digest received a higher overall rating for that pair.

## Interpretation and collection limitations

The two project RSS days tied at 4.00/5 on average. The personalized digest supplied one more useful item across ten displayed items. The browser-assisted pair and both archive pairs favored the personalized digest on overall usefulness. The pooled result is descriptive. One participant and two direct project RSS days limit conclusions about the automated workflow. The participant reported no omissions across the five pairs.

The project Python runtime encountered DNS failures during the last three study dates. For the 7 December retest, a browser read the official Hacker News front-page RSS feed and Simon Willison's Atom feed, yielding 21 and 5 eligible items respectively. The official Hacker News feed took the place of the configured HNRSS gateway. Both arms then ran through the original project ranking code, using the saved history from the two direct capture days. The project's original ratings CSV records the two direct project RSS runs. The browser-assisted rating is stored in the retest checkpoint.

Hacker News archive timestamps reflect submission time. The 6 December archive preview used default preferences and omitted local history and learned feedback. Its displayed lists and ratings are available. Its complete 79-item candidate pool could not be recovered.

## Evidence and score checks

- [Five-day scoring data](data/digest_study_ratings.csv) has one paired result for each study date. The `snapshot_file` and `rating_file` columns point to repository-relative files.
- [Daily snapshots and rating records](evidence/module_b/) preserve the order of the displayed Top 5s, the X/Y assignment, the participant's selected item numbers, and available candidate metadata. Published candidate records have titles, links, sources, and available timestamps. They omit feed descriptions. The 6 December record has only the displayed lists and the reported count of 79 candidates.
- [Original project RSS ratings](data/digest_ratings.csv) contain the two directly captured days. `uv run python eval/report_bc.py` reads this original log. Use the five-day scoring data for the totals above.

Each rating JSON keeps the blind labels X and Y. The matching snapshot maps them to `ours` and `baseline`. The useful-item count is the number of selected item indices for each arm. For example, on 4 December the baseline was X and scored 5/5, while the personalized digest was Y and scored 4/5. The participant marked three items useful in each digest that day.
