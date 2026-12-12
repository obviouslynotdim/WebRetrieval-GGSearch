"""Judging page: grade the pooled results in eval/judgments.csv from the browser.

    /judge               everyone's progress
    /judge/<name>        your questions
    /judge/q/<qid>       grade one question's results

Each of us judges our own 8 questions, so our rows sit in different parts of
the file and git merges them without conflicts.
"""
import csv
import os
from pathlib import Path

from flask import Blueprint, abort, current_app, redirect, render_template, request, url_for

ROOT = Path(__file__).resolve().parents[1]
JUDGMENTS = ROOT / "eval" / "judgments.csv"
GRADES = {"2": "Answers it", "1": "Related", "0": "Not useful"}

bp = Blueprint("judge", __name__, url_prefix="/judge")


def read_rows(path=JUDGMENTS):
    if not path.exists():
        return None, None
    with open(path, encoding="utf8", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        fields = list(reader.fieldnames)
    for extra in ("judged_by", "note"):
        if extra not in fields:
            fields.append(extra)
    for r in rows:
        r.setdefault("judged_by", "")
        r.setdefault("note", "")
    return rows, fields


def write_rows(rows, fields, path=JUDGMENTS):
    # write to a temp file and swap, so a crash never leaves half a csv
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(tmp, path)


def questions_of(rows):
    """qid -> {query, judge, total, done}, in file order."""
    out = {}
    for r in rows:
        q = out.setdefault(r["qid"], {"qid": r["qid"], "query": r["query"], "judge": r["judge"], "total": 0, "done": 0})
        q["total"] += 1
        q["done"] += r["rel"].strip() != ""
    return out


def no_sheet():
    return render_template("judge.html", view="missing", grades=GRADES)


@bp.route("/")
def overview():
    rows, _ = read_rows()
    if rows is None:
        return no_sheet()
    judges = {}
    for q in questions_of(rows).values():
        j = judges.setdefault(q["judge"], {"name": q["judge"], "total": 0, "done": 0, "questions": 0})
        j["total"] += q["total"]
        j["done"] += q["done"]
        j["questions"] += 1
    return render_template("judge.html", view="overview", judges=judges.values(), grades=GRADES)


@bp.route("/<name>")
def judge_page(name):
    rows, _ = read_rows()
    if rows is None:
        return no_sheet()
    qs = [q for q in questions_of(rows).values() if q["judge"] == name]
    if not qs:
        abort(404)
    return render_template("judge.html", view="judge", name=name, questions=qs, grades=GRADES)


@bp.route("/q/<qid>", methods=["GET", "POST"])
def question(qid):
    rows, fields = read_rows()
    if rows is None:
        return no_sheet()
    mine = [r for r in rows if r["qid"] == qid]
    if not mine:
        abort(404)

    if request.method == "POST":
        for r in mine:
            rel = request.form.get(f"rel_{r['doc_id']}", "")
            rel = rel if rel in GRADES else ""
            note = request.form.get(f"note_{r['doc_id']}", "").strip()
            if rel != r["rel"] or (rel and r["judged_by"] != r["judge"]):
                # a person saved this grade on the page (confirming or changing it)
                r["judged_by"] = r["judge"] if rel else ""
            r["rel"], r["note"] = rel, note
        write_rows(rows, fields)

        judge = mine[0]["judge"]
        if request.form.get("go") == "next":
            mine_qs = {q["qid"]: q for q in questions_of(rows).values() if q["judge"] == judge}
            ids = list(mine_qs)
            # next question of mine that still has empty grades, wrapping around
            later = ids[ids.index(qid) + 1:] + ids[:ids.index(qid)]
            unfinished = [i for i in later if mine_qs[i]["done"] < mine_qs[i]["total"]]
            if unfinished:
                return redirect(url_for("judge.question", qid=unfinished[0]))
            return redirect(url_for("judge.judge_page", name=judge))
        return redirect(url_for("judge.question", qid=qid, saved=1))

    texts = current_app.config.get("TEXTS", {})
    for r in mine:
        r["preview"] = texts.get(r["doc_id"], "")[:600]
    q = questions_of(rows)[qid]
    return render_template("judge.html", view="question", q=q, rows=mine, grades=GRADES,
                           saved=request.args.get("saved"))
