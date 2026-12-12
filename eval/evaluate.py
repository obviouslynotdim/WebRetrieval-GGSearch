"""Score every run against the judgments.

Writes eval/results.csv (one row per run and question: run, qid, p10, ndcg10, rr)
for notebooks/03_evaluation_results.ipynb, and prints averages overall and per
question tag.

Unjudged results count as not relevant. The script says how many there were;
if that number isn't small, run pool.py again and judge the new rows.

    python eval/evaluate.py
"""
import csv
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "eval"
sys.path[:0] = [str(ROOT), str(EVAL)]

from ggsearch.index import Index  # noqa: E402
from ggsearch.search import RUNS, Searcher  # noqa: E402
from pool import JUDGMENTS, load_questions  # noqa: E402

RESULTS = EVAL / "results.csv"
K = 10


def precision_at(rels, k=K):
    return sum(1 for r in rels[:k] if r > 0) / k


def dcg(rels):
    return sum((2 ** r - 1) / math.log2(i + 2) for i, r in enumerate(rels))


def ndcg_at(rels, all_rels, k=K):
    """rels: grades of the ranked results; all_rels: every grade judged for this question."""
    ideal = dcg(sorted(all_rels, reverse=True)[:k])
    return dcg(rels[:k]) / ideal if ideal > 0 else 0.0


def reciprocal_rank(rels, k=K):
    for i, r in enumerate(rels[:k]):
        if r > 0:
            return 1 / (i + 1)
    return 0.0


def load_grades(path):
    grades = defaultdict(dict)
    with open(path, encoding="utf8", newline="") as f:
        for row in csv.DictReader(f):
            if row["rel"].strip() != "":
                grades[row["qid"]][row["doc_id"]] = int(row["rel"])
    return grades


def main():
    questions = load_questions()
    grades = load_grades(JUDGMENTS) if JUDGMENTS.exists() else {}
    judged = [q for q in questions if grades.get(q["qid"])]
    if not judged:
        sys.exit("No judgments yet: run eval/pool.py and fill in the rel column of eval/judgments.csv")

    index = Index.load()
    rows, unjudged = [], defaultdict(int)
    for run, cfg in RUNS.items():
        searcher = Searcher(index, cfg)
        for q in judged:
            g = grades[q["qid"]]
            hits = searcher.search(q["query"], k=K)
            rels = []
            for h in hits:
                if h["id"] not in g:
                    unjudged[run] += 1
                rels.append(g.get(h["id"], 0))
            rows.append({"run": run, "qid": q["qid"], "p10": precision_at(rels),
                         "ndcg10": ndcg_at(rels, list(g.values())), "rr": reciprocal_rank(rels)})

    with open(RESULTS, "w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["run", "qid", "p10", "ndcg10", "rr"])
        writer.writeheader()
        writer.writerows(rows)

    print(f"{len(judged)} of {len(questions)} questions judged -> {RESULTS.relative_to(ROOT)}\n")
    print(f"{'run':<14}{'P@10':>7}{'nDCG@10':>9}{'MRR':>7}   unjudged")
    for run in RUNS:
        rs = [r for r in rows if r["run"] == run]
        mean = {m: sum(r[m] for r in rs) / len(rs) for m in ("p10", "ndcg10", "rr")}
        print(f"{run:<14}{mean['p10']:>7.3f}{mean['ndcg10']:>9.3f}{mean['rr']:>7.3f}   {unjudged[run]}")

    tags = defaultdict(set)
    for q in judged:
        for t in q["tags"].split(","):
            tags[t.strip()].add(q["qid"])
    print("\nnDCG@10 by question tag")
    print(f"{'tag':<12}{'n':>3}" + "".join(f"{run:>13}" for run in RUNS))
    for tag, qids in sorted(tags.items()):
        line = f"{tag:<12}{len(qids):>3}"
        for run in RUNS:
            vals = [r["ndcg10"] for r in rows if r["run"] == run and r["qid"] in qids]
            line += f"{sum(vals) / len(vals):>13.3f}"
        print(line)


if __name__ == "__main__":
    main()
