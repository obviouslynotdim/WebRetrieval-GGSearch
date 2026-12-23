"""Local grading page for the `recent` and `alias` (nickname) questions.

    python eval/grade.py                 # then open http://127.0.0.1:5050
    python eval/grade.py --host 0.0.0.0  # let the others open it over the same Wi-Fi

Pick your name and grade each article 2, 1 or 0 (keys work too). Every click is
saved right away to eval/grades/<name>.csv, so you can stop and come back.
When everyone is done: python eval/merge_grades.py

The page never shows which run found an article: judgments.csv doesn't record it,
and articles are listed by title.
"""
import argparse
import csv
import json
import os
import sys
import threading
from pathlib import Path

from flask import Flask, abort, redirect, render_template_string, request, url_for

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "eval")]

from ggsearch.index import ARTICLES  # noqa: E402
from pool import JUDGMENTS, load_judgments, load_questions  # noqa: E402

GRADES = ROOT / "eval" / "grades"
TAGS = {"recent", "alias"}
VALID = ("2", "1", "0")
COLUMNS = ["qid", "doc_id", "rel", "note"]

# Split by hand so everyone has 87-88 articles and exactly one "latest ..." question.
ASSIGNED = {
    "Sao": ["q06", "q10", "q21", "q29"],
    "Soun": ["q03", "q14", "q22", "q31"],
    "Kong": ["q02", "q20", "q25", "q34"],
    "Hong": ["q05", "q28", "q38"],
    "Eang": ["q04", "q12", "q40"],
}

SITES = {"oneesports": "ONE Esports", "tiebreakertimes": "Tiebreaker Times",
         "gosugamers": "GosuGamers", "vlr": "VLR.gg"}

lock = threading.Lock()


def selected_questions():
    """qids tagged recent or alias (or both)."""
    return [q["qid"] for q in load_questions() if TAGS & {t.strip() for t in q["tags"].split(",")}]


def check_assignment():
    given = sorted(qid for qids in ASSIGNED.values() for qid in qids)
    if given != sorted(selected_questions()):
        sys.exit("ASSIGNED in eval/grade.py doesn't match the recent/alias questions in questions.tsv")


def load_grades(name, folder=None):
    """(qid, doc_id) -> row, for one person."""
    path = (folder or GRADES) / f"{name}.csv"
    if not path.exists():
        return {}
    with open(path, encoding="utf8", newline="") as f:
        return {(r["qid"], r["doc_id"]): r for r in csv.DictReader(f)}


def save_grade(name, qid, doc_id, rel, note):
    with lock:
        grades = load_grades(name)
        grades[(qid, doc_id)] = {"qid": qid, "doc_id": doc_id, "rel": rel, "note": note}
        GRADES.mkdir(exist_ok=True)
        # write a copy, then swap it in, so a crash can't leave half a file
        tmp = GRADES / f"{name}.csv.tmp"
        with open(tmp, "w", encoding="utf8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(grades[k] for k in sorted(grades))
        os.replace(tmp, GRADES / f"{name}.csv")


def load_work():
    """name -> list of articles to grade, in question then title order."""
    rows = load_judgments()
    if not rows:
        sys.exit(f"{JUDGMENTS.relative_to(ROOT)} is missing: run python eval/pool.py first")
    wanted = {r["doc_id"] for r in rows}
    texts = {}
    with open(ARTICLES, encoding="utf8") as f:
        for line in f:
            art = json.loads(line)
            if art["id"] in wanted:
                texts[art["id"]] = art["text"]
    work = {}
    for name, qids in ASSIGNED.items():
        mine = [r for r in rows if r["qid"] in qids]
        missing = [r["doc_id"] for r in mine if r["doc_id"] not in texts]
        if missing:
            sys.exit(f"{len(missing)} pooled articles aren't in articles.jsonl: is your data/ folder up to date?")
        # only these fields reach the page
        work[name] = [{k: r[k] for k in ("qid", "query", "title", "source", "date", "url", "doc_id")}
                      | {"site": SITES.get(r["source"], r["source"]), "text": texts[r["doc_id"]]} for r in mine]
    return work


STYLE = """
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  body { font: 17px/1.6 system-ui, sans-serif; margin: 0; color: #1c2024; background: #f5f6f7; }
  main { max-width: 760px; margin: 0 auto; padding: 20px 20px 210px; }
  a { color: #0b5cad; }
  .bar { display: flex; justify-content: space-between; gap: 12px; font-size: 14px; color: #5a636c; }
  progress { width: 100%; height: 8px; margin: 10px 0 18px; }
  .question { background: #fff3c9; border-radius: 8px; padding: 10px 16px; margin-bottom: 20px; }
  .question b { display: block; font-size: 22px; line-height: 1.35; }
  .question small { display: block; }
  h1 { font-size: 25px; line-height: 1.3; margin: 0 0 6px; }
  .meta { color: #5a636c; font-size: 15px; }
  .text { overflow-wrap: anywhere; }
  form { position: fixed; bottom: 0; left: 0; right: 0; background: #fff; border-top: 1px solid #ccd1d6; }
  form > div { max-width: 760px; margin: 0 auto; padding: 12px 20px; }
  .grades { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }
  button { font: inherit; padding: 8px; border: 2px solid #aab2ba; border-radius: 8px; background: #fff;
           color: inherit; cursor: pointer; }
  button b { display: block; font-size: 22px; line-height: 1.2; }
  button span { font-size: 13px; line-height: 1.3; display: block; }
  button:hover { border-color: #0b5cad; }
  button.chosen { border-color: #0b5cad; background: #e2effc; }
  input { font: inherit; font-size: 16px; width: 100%; box-sizing: border-box; padding: 6px 10px; margin: 10px 0 6px;
          border: 1px solid #aab2ba; border-radius: 6px; }
  li { margin: 8px 0; }
</style>
"""

HOME = "<!doctype html><html lang='en'><title>Grading</title>" + STYLE + """
<main>
  <h1>Who is grading?</h1>
  <ul>{% for p in people %}
    <li><a href="{{ url_for('person', name=p.name) }}">{{ p.name }}</a>: {{ p.done }} of {{ p.total }} graded</li>
  {% endfor %}</ul>
  <h2>Rules</h2>
  <ul>
    <li><b>2</b>: answers the question, or is exactly the news asked for</li>
    <li><b>1</b>: about the right thing and somewhat useful, but doesn't answer it</li>
    <li><b>0</b>: not useful</li>
    <li>Judge the article, not the headline.</li>
    <li>"Latest" questions: judge against the newest thing in our data, which ends 12 Dec 2026.
        Old news is a 0 or 1, not a 2.</li>
    <li>If the question names a game or league, the wrong game is a 0. If it doesn't, either game can count.</li>
    <li>Not sure between two grades? Pick the lower one and leave a note.</li>
  </ul>
</main></html>"""

PAGE = "<!doctype html><html lang='en'><title>{{ name }}: {{ n }} of {{ total }}</title>" + STYLE + """
<main>
  <div class="bar"><span><a href="{{ url_for('home') }}">{{ name }}</a> · article {{ n }} of {{ total }}</span>
    <span>{{ done }} graded, {{ total - done }} left</span></div>
  <progress value="{{ done }}" max="{{ total }}"></progress>
  <div class="question"><b>{{ a.query }}</b>
    {% if recent %}<small>Judge against the newest thing in our data (ends 12 Dec 2026).</small>{% endif %}</div>
  <h1>{{ a.title }}</h1>
  <div class="meta">{{ a.date }} · {{ a.site }} · <a href="{{ a.url }}" target="_blank" rel="noopener noreferrer">open original</a></div>
  <div class="text">{% for p in a.text.split('\\n') if p.strip() %}<p>{{ p }}</p>{% endfor %}</div>
</main>
<form method="post"><div>
  <div class="grades">{% for value, label in labels %}
    <button name="rel" value="{{ value }}" {% if grade.rel == value %}class="chosen" aria-pressed="true"{% endif %}>
      <b>{{ value }}</b><span>{{ label }}</span></button>{% endfor %}
  </div>
  <input name="note" value="{{ grade.note }}" placeholder="Note (optional, saved when you click a grade)"
         aria-label="Note" autocomplete="off">
  <div class="bar">
    <span>{% if n > 1 %}<a id="prev" href="{{ url_for('article', name=name, n=n - 1) }}">← Previous</a>{% endif %}</span>
    <span>Keys: 2, 1, 0, ← →</span>
    <span>{% if n < total %}<a id="next" href="{{ url_for('article', name=name, n=n + 1) }}">Next →</a>{% endif %}</span>
  </div>
</div></form>
<script>
  // Enter in the note box would otherwise press the first button and save a 2
  document.querySelector('input').addEventListener('keydown', e => { if (e.key === 'Enter') e.preventDefault(); });
  let sent = false;
  document.querySelector('form').addEventListener('submit', e => { if (sent) e.preventDefault(); sent = true; });
  document.addEventListener('keydown', e => {
    if (e.target.tagName === 'INPUT' || e.metaKey || e.ctrlKey || e.altKey || e.repeat) return;
    if (['0', '1', '2'].includes(e.key)) document.querySelector(`button[value="${e.key}"]`).click();
    if (e.key === 'ArrowLeft') document.getElementById('prev')?.click();
    if (e.key === 'ArrowRight') document.getElementById('next')?.click();
  });
</script></html>"""

DONE = "<!doctype html><html lang='en'><title>Done</title>" + STYLE + """
<main><h1>All {{ total }} graded. Thanks, {{ name }}!</h1>
<p>Saved in <code>eval/{{ folder }}/{{ name }}.csv</code>.
<a href="{{ url_for('article', name=name, n=1) }}">Check my grades</a> · <a href="{{ url_for('home') }}">Back</a></p>
</main></html>"""

LABELS = [("2", "answers it"), ("1", "related, not the answer"), ("0", "not useful")]


def create_app(work):
    app = Flask(__name__)
    recent = {q["qid"] for q in load_questions() if "recent" in q["tags"].split(",")}

    def todo(name):
        """Article numbers (from 1) this person hasn't graded yet."""
        grades = load_grades(name)
        return [n for n, a in enumerate(work[name], 1) if (a["qid"], a["doc_id"]) not in grades]

    @app.get("/")
    def home():
        people = [{"name": name, "total": len(items), "done": len(items) - len(todo(name))}
                  for name, items in work.items()]
        return render_template_string(HOME, people=people)

    @app.get("/<name>")
    def person(name):
        if name not in work:
            abort(404)
        left = todo(name)
        if not left:
            return render_template_string(DONE, name=name, total=len(work[name]), folder=GRADES.name)
        return redirect(url_for("article", name=name, n=left[0]))

    @app.route("/<name>/<int:n>", methods=["GET", "POST"])
    def article(name, n):
        if name not in work or not 1 <= n <= len(work[name]):
            abort(404)
        a = work[name][n - 1]
        if request.method == "POST":
            rel = request.form.get("rel")
            if rel not in VALID:
                abort(400)
            save_grade(name, a["qid"], a["doc_id"], rel, request.form.get("note", "").strip())
            after = [m for m in todo(name) if m > n]
            return redirect(url_for("article", name=name, n=after[0]) if after else url_for("person", name=name))
        grade = load_grades(name).get((a["qid"], a["doc_id"]), {"rel": "", "note": ""})
        return render_template_string(PAGE, name=name, n=n, total=len(work[name]), a=a, grade=grade, labels=LABELS,
                                      done=len(work[name]) - len(todo(name)), recent=a["qid"] in recent)

    return app


def main():
    parser = argparse.ArgumentParser(description="Local grading page")
    parser.add_argument("--host", default="127.0.0.1", help="0.0.0.0 lets others on the same network open it")
    parser.add_argument("--port", type=int, default=5050)
    args = parser.parse_args()
    check_assignment()
    work = load_work()
    for name, items in work.items():
        print(f"  {name:<5} {len(ASSIGNED[name])} questions, {len(items)} articles")
    create_app(work).run(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
