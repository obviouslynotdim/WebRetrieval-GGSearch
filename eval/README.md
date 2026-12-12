# Evaluation

40 test questions (`questions.tsv`), judged by us, used to compare the ranking runs
in `ggsearch/search.py` (`bm25`, `alias`, `title`, `fresh`, `fresh_always`, `game`, `full`).

## Steps

1. Finish crawling and rebuild: `python -m ggsearch.clean && python -m ggsearch.dedup && python -m ggsearch.index`
2. `python eval/pool.py` makes `judgments.csv`: the top 10 of every run for every question,
   merged and sorted by title, so you can't tell which run found what. Each of us gets 8 questions.
3. Judge: run the app (`python -m app`), open http://127.0.0.1:5000/judge, pick your name
   and click a grade for each result. It saves into `judgments.csv` as you go; commit it when
   you're done. (Or open the csv in Excel / Google Sheets, filter on your name, fill in `rel`.)
4. `python eval/evaluate.py` writes `results.csv` and prints the scores.
5. Open `notebooks/03_evaluation_results.ipynb` for charts and significance tests.

If the ranker or the data changes, run `pool.py` again. It keeps every grade already filled in
and only adds rows that are new, so you only judge those.

## Judging rules

Open the link and read enough of the article to decide. Judge the article, not the headline.

| rel | meaning | example for "who won TI11" |
|---|---|---|
| 2 | answers the question, or is exactly the news asked for | "Tundra Esports win TI11" |
| 1 | about the right thing and somewhat useful, but doesn't answer it | TI11 grand final preview |
| 0 | not useful | a TI10 article, a hero guide |

- **"latest" questions:** judge against the newest thing in our data (data ends Dec 2026).
  An old roster change is a 0 or 1, not a 2, for "latest Dota 2 roster changes".
- **Ambiguous names** ("Liquid", "Falcons"): if the question names a game or league, the wrong
  game is a 0. If it doesn't, either game can count.
- **Not sure between two grades?** Pick the lower one and add a note in a new column.
- Several of us are fans: judge what the article says, not who you support.

## Tags

The `tags` column groups questions by what they test, and `evaluate.py` prints nDCG@10 per tag:

- `alias`: uses a nickname (RRQ, TI, PRX...). For research question 2, compare `bm25` with `alias`.
- `recent`: asks for something recent. For research question 1, compare `bm25`, `fresh` (only on
  recent-sounding queries) and `fresh_always`.
- `ambiguous`: team names that are normal words or exist in several games.
- `cross-site`: stories more than one site covered. Useful for research question 3.

## Checking the story grouping

`python eval/story_check.py` picks 50 random multi-article stories into `story_check.csv`.
Mark each `y` (all the same story) or `n`, then run it again to get the grouping's precision.
Report it next to the "how much news is repeated" number for research question 3.
