"""Small check of the automatic grades: 50 random articles, 10 per person.

    python eval/check.py             # then open http://127.0.0.1:5056
    python eval/check.py --compare   # when everyone is done: how often we agree

Same page as grade.py. The automatic grades are not shown, so each answer is
the person's own. Answers are saved to eval/check_grades/<name>.csv.
"""
import argparse
import csv
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import grade  # noqa: E402

CHECK = grade.ROOT / "eval" / "check_grades"
AUTOMATIC = grade.ROOT / "eval" / "claude_grades.csv"
EACH, SEED = 10, 7  # fixed seed, so a restart shows the same articles


def sample(work):
    names = list(work)
    items = sorted((a for rows in work.values() for a in rows), key=lambda a: (a["qid"], a["doc_id"]))
    picked = random.Random(SEED).sample(items, EACH * len(names))
    return {n: sorted(picked[i * EACH:(i + 1) * EACH], key=lambda a: a["qid"]) for i, n in enumerate(names)}


def compare(work):
    with open(AUTOMATIC, encoding="utf8", newline="") as f:
        auto = {(r["qid"], r["doc_id"]): r["rel"] for r in csv.DictReader(f)}
    pairs = []
    for name, items in work.items():
        ours = grade.load_grades(name, CHECK)
        mine = [(ours[k]["rel"], auto[k]) for a in items if (k := (a["qid"], a["doc_id"])) in ours]
        print(f"  {name:<5} {len(mine)} of {len(items)} done, {sum(x == y for x, y in mine)} the same")
        pairs += mine
    if not pairs:
        sys.exit("Nothing checked yet")
    n = len(pairs)
    print(f"\nsame grade: {sum(x == y for x, y in pairs)} of {n}")
    print(f"same on useful (1 or 2) or not (0): {sum((x > '0') == (y > '0') for x, y in pairs)} of {n}")
    if n < sum(map(len, work.values())):
        print("NOT FINISHED: don't use these numbers yet")


def main():
    parser = argparse.ArgumentParser(description="Check a sample of the automatic grades")
    parser.add_argument("--compare", action="store_true")
    parser.add_argument("--port", type=int, default=5056)
    args = parser.parse_args()
    work = sample(grade.load_work())
    if args.compare:
        return compare(work)
    grade.GRADES = CHECK
    grade.create_app(work).run(host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
