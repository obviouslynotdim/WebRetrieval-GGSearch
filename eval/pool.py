"""Make the judging sheet: eval/judgments.csv.

For every question, the top 10 of every run in RUNS are pooled into one list,
sorted by title so judges can't tell which run found what. Each judge gets 8
questions. Fill in the `rel` column:

    2  answers the question (or is exactly the news asked for)
    1  related and somewhat useful, but not the answer
    0  not useful

`judged_by` is filled in by the /judge page with the name of whoever saved
the grade.

Re-running keeps every rel already filled in and only adds new rows, so it's
safe after re-crawling or changing the ranker.

    python eval/pool.py
"""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ggsearch.index import Index  # noqa: E402
from ggsearch.search import RUNS, Searcher  # noqa: E402

EVAL = ROOT / "eval"
QUESTIONS = EVAL / "questions.tsv"
JUDGMENTS = EVAL / "judgments.csv"
DEPTH = 10
JUDGES = ["Sethavathanak", "Layeang", "Sokhunmony", "Visal", "Haysan"]
COLUMNS = ["judge", "qid", "query", "title", "source", "date", "url", "doc_id", "rel", "judged_by", "note"]


def load_questions(path=QUESTIONS):
    with open(path, encoding="utf8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def load_judgments(path=JUDGMENTS):
    if not path.exists():
        return []
    with open(path, encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def main():
    questions = load_questions()
    index = Index.load()
    searchers = [Searcher(index, cfg) for cfg in RUNS.values()]

    rows = {(r["qid"], r["doc_id"]): r for r in load_judgments()}
    per_judge = -(-len(questions) // len(JUDGES))
    added = 0

    for i, q in enumerate(questions):
        judge = JUDGES[i // per_judge]
        for s in searchers:
            for hit in s.search(q["query"], k=DEPTH):
                key = (q["qid"], hit["id"])
                if key in rows:
                    continue
                rows[key] = {"judge": judge, "qid": q["qid"], "query": q["query"], "title": hit["title"],
                             "source": hit["source"], "date": hit["date"][:10], "url": hit["url"],
                             "doc_id": hit["id"], "rel": "", "judged_by": "", "note": ""}
                added += 1

    ordered = sorted(rows.values(), key=lambda r: (r["qid"], r["title"].lower()))
    with open(JUDGMENTS, "w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, restval="")
        writer.writeheader()
        writer.writerows(ordered)

    todo = sum(1 for r in ordered if r["rel"] == "")
    print(f"{len(ordered)} rows in {JUDGMENTS.relative_to(ROOT)} ({added} new, {todo} still to judge)")
    for judge in JUDGES:
        n = sum(1 for r in ordered if r["judge"] == judge and r["rel"] == "")
        print(f"  {judge:<14} {n} to judge")


if __name__ == "__main__":
    main()
