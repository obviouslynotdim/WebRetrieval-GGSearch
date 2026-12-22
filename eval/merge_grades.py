"""Copy everyone's grades from eval/grades/<name>.csv into eval/judgments.csv.

Fills in rel, judged_by and note, and changes nothing else. Safe to run again
after more grading. judgments.csv is backed up first if it already has grades.
A grade that someone else already put in judgments.csv is kept and reported.

    python eval/merge_grades.py
"""
import csv
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "eval")]

from grade import ASSIGNED, GRADES, VALID, load_grades  # noqa: E402
from pool import JUDGMENTS  # noqa: E402


def merge(rows, grades):
    """Fill in rows from grades (name -> {(qid, doc_id): row}). Returns (number filled in or changed, problems)."""
    by_key = {(r["qid"], r["doc_id"]): r for r in rows}
    changed, problems = 0, []
    for name, mine in grades.items():
        for key, g in mine.items():
            where = f"{name} {key[0]} {key[1]}"
            row = by_key.get(key)
            if g["rel"] not in VALID:
                problems.append(f"{where}: grade {g['rel']!r} is not 2, 1 or 0, skipped")
            elif key[0] not in ASSIGNED[name]:
                problems.append(f"{where}: not {name}'s question, skipped")
            elif row is None:
                problems.append(f"{where}: not in judgments.csv, skipped")
            elif row["rel"].strip() and row["judged_by"] != name:
                if row["rel"].strip() != g["rel"]:
                    problems.append(f"{where}: already graded {row['rel']} by {row['judged_by'] or 'someone'}, kept that")
            elif (row["rel"], row["judged_by"], row["note"]) != (g["rel"], name, g["note"]):
                row.update(rel=g["rel"], judged_by=name, note=g["note"])
                changed += 1
    return changed, problems


def main():
    if not JUDGMENTS.exists():
        sys.exit("eval/judgments.csv is missing: run python eval/pool.py first")
    with open(JUDGMENTS, encoding="utf8", newline="") as f:
        reader = csv.DictReader(f)
        columns, rows = reader.fieldnames, list(reader)

    had_grades = any(r["rel"].strip() for r in rows)
    changed, problems = merge(rows, {name: load_grades(name, GRADES) for name in ASSIGNED})

    if changed:
        if had_grades:
            backup = JUDGMENTS.with_name(f"judgments.backup-{datetime.now():%Y%m%d-%H%M%S}.csv")
            shutil.copy2(JUDGMENTS, backup)
            print(f"backed up the old grades to {backup.name}")
        tmp = JUDGMENTS.with_name("judgments.csv.tmp")
        with open(tmp, "w", encoding="utf8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
        tmp.replace(JUDGMENTS)
    print(f"{changed} grades added or changed in {JUDGMENTS.name}")
    for p in problems:
        print("  !", p)

    unfinished = []
    for name, qids in ASSIGNED.items():
        mine = [r for r in rows if r["qid"] in qids]
        done = sum(1 for r in mine if r["rel"].strip())
        print(f"  {name:<5} {done} of {len(mine)} graded")
        unfinished += [q for q in qids if any(r["qid"] == q and not r["rel"].strip() for r in mine)]
    if unfinished:
        print(f"\nNOT READY: {len(unfinished)} questions aren't fully graded ({', '.join(sorted(unfinished))}).")
        print("evaluate.py counts ungraded articles as not relevant, so don't use its scores yet.")
    else:
        print("\nAll graded. Next: python eval/evaluate.py")


if __name__ == "__main__":
    main()
