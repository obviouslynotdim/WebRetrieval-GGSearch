"""GGSearch web page.

    flask --app app run --debug        (from the project root)
    python -m app

Needs the index: python -m ggsearch.clean && python -m ggsearch.dedup && python -m ggsearch.index
"""
import json
import re
import time
from collections import Counter, defaultdict
from datetime import date

from flask import Flask, jsonify, render_template, request
from markupsafe import Markup, escape

from app.judge import bp as judge_bp
from ggsearch.index import ARTICLES, INDEX_PATH, Index
from ggsearch.search import RUNS, Searcher

PER_PAGE = 10
GAMES = {"mlbb": "MLBB", "dota2": "Dota 2", "valorant": "Valorant"}
SOURCES = {"oneesports": "ONE Esports", "tiebreakertimes": "Tiebreaker Times", "gosugamers": "GosuGamers",
           "vlr": "VLR.gg"}
MODES = {"full": "GGSearch", "bm25": "Plain BM25"}
EXAMPLES = ["RRQ roster change", "who won TI11", "latest Dota 2 roster changes", "MPL PH finals MVP",
            "Paper Rex Masters", "Blacklist International M3"]

# home page cards: what GGSearch does on top of plain BM25, each with a query that shows it.
# compare=True adds a link to the same query with plain BM25
HIGHLIGHTS = [
    {"title": "Team nicknames",
     "text": "RRQ is Rex Regum Qeon, TI is The International. Both names find the same articles.",
     "query": "TI grand final", "compare": True},
    {"title": "Knows what's recent",
     "text": "Ask for the latest and newer articles move up. Other questions aren't affected.",
     "query": "latest Dota 2 roster changes", "compare": True},
    {"title": "Guesses the game",
     "text": "Team Falcons play MLBB and Dota 2. Mention TI, MPL or VCT and the other games drop down the list.",
     "query": "Falcons TI", "compare": True},
    {"title": "Headlines count more",
     "text": "Words in the title weigh more than a passing mention deep in the article.",
     "query": "KarlTzy MVP", "compare": True},
    {"title": "Same story, one result",
     "text": "When several sites cover the same news, you get one result with the others folded under it.",
     "query": "OhMyV33nus MVP"},
    {"title": "Patch numbers",
     "text": "Version numbers stay whole, so 7.39 doesn't match every patch ever released.",
     "query": "Dota 2 patch 7.39"},
    {"title": "Filters",
     "text": "Narrow by game and date, and hide hero guides and skin posts.",
     "query": "Team Liquid", "params": {"game": "valorant", "since": "2025-01-01", "guides": "hide"}},
]


def load_texts():
    texts = {}
    with open(ARTICLES, encoding="utf8") as f:
        for line in f:
            art = json.loads(line)
            texts[art["id"]] = art["text"]
    return texts


def snippet(text, words, length=260):
    """Best matching bit of the article, html-escaped, with query words in <mark>."""
    if not text:
        return ""
    pattern = None
    if words:
        alts = sorted((re.escape(w).replace(r"\ ", r"\s+") for w in words), key=len, reverse=True)
        pattern = re.compile(r"\b(" + "|".join(alts) + r")\b", re.IGNORECASE)

    paras = [p for p in text.split("\n") if p.strip()]
    best = paras[0]
    if pattern:
        best = max(paras, key=lambda p: len({m.lower() for m in pattern.findall(p)}))

    if len(best) > length:
        first = pattern.search(best) if pattern else None
        start = max(0, (first.start() if first else 0) - length // 3)
        start = best.rfind(" ", 0, start) + 1 if start else 0
        cut = best[start:start + length]
        cut = cut[:cut.rfind(" ")] if " " in cut else cut
        best = ("… " if start else "") + cut + " …"

    html = str(escape(best))
    if pattern:
        html = pattern.sub(lambda m: f"<mark>{m.group(0)}</mark>", html)
    return Markup(html)


def explain(searcher, query, game):
    """Short notes on what the ranker did with this query, shown above results."""
    if searcher.config is RUNS["bm25"]:
        return []
    notes = []
    terms, recent = searcher.query_terms(query)
    aliases = searcher.index.aliases
    names = defaultdict(list)
    for phrase, canonical in aliases.phrases.items():
        names[canonical].append(" ".join(phrase))
    for t in dict.fromkeys(terms):
        if t in aliases.games and len(names[t]) > 1:
            longest = max(names[t], key=len)
            if longest != t:
                notes.append(f"“{t.upper() if len(t) <= 4 else t}” also matches “{longest}”")
    if recent:
        notes.append("sounds recent, so newer articles are ranked higher")
    hint = aliases.game_hint(terms)
    if hint and not game:
        notes.append(f"looks like a {GAMES[hint]} question, other games ranked lower")
    return notes


def nice_date(iso):
    d = date.fromisoformat(iso[:10])
    return f"{d.day} {d.strftime('%b %Y')}"


def create_app():
    app = Flask(__name__)

    if not INDEX_PATH.exists():
        @app.route("/")
        def missing():
            return ("No index yet. Run: python -m ggsearch.clean && python -m ggsearch.dedup "
                    "&& python -m ggsearch.index"), 503
        return app

    index = Index.load()
    searchers = {mode: Searcher(index, RUNS[mode]) for mode in MODES}
    texts = load_texts()
    app.config["TEXTS"] = texts
    app.register_blueprint(judge_bp)
    clusters = defaultdict(list)
    for n, doc in enumerate(index.docs):
        clusters[doc["cluster_id"]].append(n)

    stats = {
        "articles": len(index),
        "sources": len({d["source"] for d in index.docs}),
        "first": nice_date(str(index.date.min())),
        "last": nice_date(str(index.date.max())),
        "by_game": Counter(d["game"] for d in index.docs),
        "by_source": Counter(d["source"] for d in index.docs),
        "stories": sum(1 for members in clusters.values() if len(members) > 1),
    }

    app.jinja_env.filters["nice_date"] = nice_date
    # for page links: same search, different page, without empty params in the url
    app.jinja_env.filters["dict_update"] = lambda d, **kw: {k: v for k, v in {**d, **kw}.items() if v not in ("", None)}

    def run_search(args):
        q = args.get("q", "").strip()
        mode = args.get("mode") if args.get("mode") in MODES else "full"
        game = args.get("game") if args.get("game") in GAMES else None
        since = args.get("since") or None
        until = args.get("until") or None
        guides = args.get("guides") != "hide"
        page = max(1, args.get("page", 1, type=int))
        searcher = searchers[mode]

        t0 = time.perf_counter()
        hits = searcher.search(q, k=PER_PAGE + 1, offset=(page - 1) * PER_PAGE,
                               game=game, since=since, until=until, guides=guides) if q else []
        took = (time.perf_counter() - t0) * 1000
        has_next = len(hits) > PER_PAGE
        hits = hits[:PER_PAGE]

        words = searcher.highlight_terms(q) if q else set()
        for h in hits:
            h["snippet"] = snippet(texts.get(h["id"], ""), words)
            h["also"] = [index.docs[n] for n in clusters[h["cluster_id"]] if index.docs[n]["id"] != h["id"]]

        params = {"q": q, "mode": mode, "game": game or "", "since": since or "", "until": until or "",
                  "guides": "" if guides else "hide", "page": page}
        return hits, params, has_next, took, (explain(searcher, q, game) if q else [])

    @app.route("/")
    def home():
        try:
            hits, params, has_next, took, notes = run_search(request.args)
        except ValueError:
            return render_template("index.html", error="Dates should look like 2025-01-31.", params=request.args,
                                   hits=[], games=GAMES, sources=SOURCES, modes=MODES, stats=stats,
                                   examples=EXAMPLES, highlights=HIGHLIGHTS, notes=[]), 400
        return render_template("index.html", hits=hits, params=params, has_next=has_next, took=took,
                               notes=notes, games=GAMES, sources=SOURCES, modes=MODES, stats=stats,
                               examples=EXAMPLES, highlights=HIGHLIGHTS, error=None)

    @app.route("/api/search")
    def api_search():
        try:
            hits, params, has_next, took, notes = run_search(request.args)
        except ValueError:
            return jsonify(error="bad date, use YYYY-MM-DD"), 400
        out = [{k: h[k] for k in ("id", "url", "title", "source", "game", "date", "score", "cluster_id")}
               | {"also": [a["url"] for a in h["also"]]} for h in hits]
        return jsonify(query=params, results=out, has_next=has_next, ms=round(took, 1), notes=notes)

    return app
