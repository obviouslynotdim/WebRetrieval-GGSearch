"""Check by hand whether the story grouping (ggsearch/dedup.py) is right.

First run: picks 50 random stories with more than one article and writes
eval/story_check.csv. For each one, read the titles (open the links if you
need to) and put in `correct`:

    y  all the articles are about the same story
    n  at least one doesn't belong

and your name in `checked_by`.

Run again after filling it in to get the precision of the grouping, which
goes in the report next to the "how much news is repeated" number.

    python eval/story_check.py
"""
import csv
import json
import random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARTICLES = ROOT / "data" / "processed" / "articles.jsonl"
CHECK = ROOT / "eval" / "story_check.csv"
SAMPLE = 50
SEED = 4  # fixed, so re-running picks the same stories


def make_sheet():
    clusters = defaultdict(list)
    with open(ARTICLES, encoding="utf8") as f:
        for line in f:
            art = json.loads(line)
            clusters[art["cluster_id"]].append(art)

    multi = sorted(cid for cid, arts in clusters.items() if len(arts) > 1)
    picked = random.Random(SEED).sample(multi, min(SAMPLE, len(multi)))

    with open(CHECK, "w", encoding="utf8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["cluster_id", "articles", "sites", "titles", "urls", "correct", "checked_by"])
        for cid in picked:
            arts = sorted(clusters[cid], key=lambda a: a["date"])
            writer.writerow([
                cid, len(arts), len({a["source"] for a in arts}),
                " || ".join(f"[{a['source']} {a['date'][:10]}] {a['title']}" for a in arts),
                " ".join(a["url"] for a in arts),
                "", "",
            ])
    print(f"{len(picked)} of {len(multi)} multi-article stories -> {CHECK.relative_to(ROOT)}")
    print("fill in the `correct` column with y or n, then run this again")


def score():
    with open(CHECK, encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    marked = [r for r in rows if r["correct"].strip().lower() in ("y", "n")]
    if not marked:
        print(f"{CHECK.relative_to(ROOT)} has no y/n marks yet")
        return
    right = sum(r["correct"].strip().lower() == "y" for r in marked)
    cross = [r for r in marked if int(r["sites"]) > 1]
    cross_right = sum(r["correct"].strip().lower() == "y" for r in cross)
    print(f"{right}/{len(marked)} stories grouped correctly ({right / len(marked):.0%})")
    if cross:
        print(f"  across sites: {cross_right}/{len(cross)} ({cross_right / len(cross):.0%})")
    if len(marked) < len(rows):
        print(f"  {len(rows) - len(marked)} rows not marked yet")


if __name__ == "__main__":
    score() if CHECK.exists() else make_sheet()
