# GGSearch results

Fill this in after judging. Numbers come from `python eval/evaluate.py`,
`python eval/story_check.py` and `notebooks/03_evaluation_results.ipynb`.

## Data

Snapshot of 13,858 articles.

| Source | MLBB | Dota 2 | Valorant | Total |
|---|---|---|---|---|
| ONE Esports | 2,257 | 2,317 | 1,972 | 6,546 |
| Tiebreaker Times | 2,319 | | | 2,319 |
| GosuGamers | 633 | 1,391 | 483 | 2,507 |
| VLR.gg | | | 2,486 | 2,486 |
| **Total** | 5,209 | 3,708 | 4,941 | **13,858** |

Articles from 20 Feb 2019 to 12 Dec 2026. 871 are marked as guides (hero builds, skins).

## Overall (40 questions, top 10)

| Run | P@10 | nDCG@10 | MRR | nDCG vs BM25 | better / worse | paired t-test p | Wilcoxon p |
|---|---|---|---|---|---|---|---|
| `bm25` (baseline) | | | | | | | |
| `alias` | | | | | | | |
| `title` | | | | | | | |
| `fresh` (recent queries only) | | | | | | | |
| `fresh_always` | | | | | | | |
| `game` (aliases + game hint) | | | | | | | |
| `full` | | | | | | | |

## Research question 1: does ranking newer articles higher help for recent events?

Compare `bm25`, `fresh` (boost only for recent-sounding queries) and `fresh_always` on the
questions tagged `recent` and on the rest (`evaluate.py` prints nDCG@10 per tag).

| nDCG@10 | `bm25` | `fresh` | `fresh_always` |
|---|---|---|---|
| 5 "latest ..." questions | | | |
| 35 other questions | | | |

## Research question 2: do team nicknames help?

Compare `bm25` and `alias` on the 15 questions tagged `alias`, and overall.

## Research question 3: how much news is the same story, and does grouping help?

Measured by `python -m ggsearch.dedup` on the snapshot above:

- MinHash (near-identical text) finds 22 pairs (20 articles in 8 groups), all from the same site
  (templated giveaway posts, repeated schedule and ticket pages). Sites rewrite news in their own
  words, so copied text is almost nonexistent.
- The same-story rule (same game, within 2 days, at least 25% shared key words) finds 163
  cross-site pairs. Together: 161 stories with more than one article (153 of them across sites),
  335 articles, **2.4%** of all articles. The proposal expected much more repeated news.
- Grouping precision: mark the 50 sampled groups in `eval/story_check.csv`, then run
  `python eval/story_check.py`.

## Limits

- Judgments are pooled from our own 7 runs, so an article none of them found is never
  judged. That favours our runs over an outside system, not one run over another.
- 40 questions, 5 of them "recent": enough for the overall result, small for per-tag claims.
- The settings (title weight 0.5, freshness 2x with a 365-day half-life, story cutoff 0.25)
  were picked by looking at examples, not tuned on the test questions.
