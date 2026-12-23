# GGSearch results

**The grades were made by an AI (Claude), not by the team, and we haven't checked them yet.** 470 of the
909 were graded from the title, the opening and the best-matching passage, not the full article.

Grades: `eval/claude_grades_all.csv`. Scores per question: `eval/claude_results_all.csv`, calculated with
the functions in `eval/evaluate.py`. The team's own grades go in `eval/judgments.csv`, kept separate.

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
| `bm25` (baseline) | 0.678 | 0.615 | 0.812 | | | | |
| `alias` | 0.688 | 0.645 | 0.848 | +0.030 | 22 / 10 | 0.012 | 0.013 |
| `title` | 0.665 | 0.660 | 0.821 | +0.045 | 21 / 14 | 0.045 | 0.108 |
| `fresh` (recent queries only) | 0.745 | 0.679 | 0.847 | +0.065 | 4 / 1 | 0.055 | 0.080 |
| `fresh_always` | 0.545 | 0.512 | 0.640 | -0.103 | 8 / 30 | 0.119 | 0.028 |
| `game` (aliases + game hint) | 0.705 | 0.657 | 0.848 | +0.042 | 24 / 9 | 0.008 | 0.002 |
| `full` | **0.810** | **0.787** | **0.933** | +0.172 | 29 / 7 | <0.001 | <0.001 |

`full` is better than plain BM25 on 29 questions, worse on 7 and the same on 4. Most of the gain comes from
the 18 questions tagged `alias` or `recent` (nDCG@10 0.448 to 0.763). On the other 22 it is smaller
(0.751 to 0.806, t-test p = 0.011).

Known weak spot: "MPL PH Season 15 playoffs" scores 0 with both, because the top 10 is mostly other seasons.

## Research question 1: does ranking newer articles higher help for recent events?

Compare `bm25`, `fresh` (boost only for recent-sounding queries) and `fresh_always` on the
questions tagged `recent` and on the rest (`evaluate.py` prints nDCG@10 per tag).

| nDCG@10 | `bm25` | `fresh` | `fresh_always` |
|---|---|---|---|
| 5 "latest ..." questions | 0.065 | 0.582 | 0.582 |
| 35 other questions | 0.693 | 0.693 | 0.502 |

Yes, but only for searches that sound recent. Boosting newer articles on every search makes the other
questions worse. Two cautions: there are only 5 "latest" questions, and the grading rules give newer
articles higher grades on them, so part of that gain is expected.

## Research question 2: do team nicknames help?

Compare `bm25` and `alias` on the 15 questions tagged `alias`, and overall.

| nDCG@10 | `bm25` | `alias` | better / worse |
|---|---|---|---|
| 15 nickname questions | 0.519 | 0.582 | 11 / 1 |
| All 40 questions | 0.615 | 0.645 | 22 / 10 |

Yes, a little.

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

- Graded by one AI, with no check yet of how often people agree with it. `python eval/check.py` does that
  for a sample of 50 articles from the `alias` and `recent` questions.
- Judgments are pooled from our own 7 runs, so an article none of them found is never
  judged. That favours our runs over an outside system, not one run over another.
- 40 questions, 5 of them "recent": enough for the overall result, small for per-tag claims.
- The settings (title weight 0.5, freshness 2x with a 365-day half-life, story cutoff 0.25)
  were picked by looking at examples, not tuned on the test questions.
