"""GGSearch web app.

    python -m app                      http://127.0.0.1:5000
    DEBUG=1 python -m app              same thing, auto-reloads (local only)

Pages:
    /                   home: search, latest news, big stories, per-game rows
    /search?q=...       search results
    /game/<game>        latest news for one game
    /story/<cluster>    every site's article about one story
    /about              how it works
    /api/search?q=...   results as JSON

Needs the index: python -m ggsearch.clean && python -m ggsearch.dedup && python -m ggsearch.index
"""
import json
import re
import time
import zlib
from collections import Counter, defaultdict
from datetime import date
from itertools import islice, zip_longest

import numpy as np
from flask import Flask, abort, jsonify, redirect, render_template, request, url_for
from markupsafe import Markup, escape

from ggsearch.index import ARTICLES, INDEX_PATH, Index, open_data
from ggsearch.search import RUNS, Searcher

PER_PAGE = 10
GRID_PAGE = 24
GAMES = {"mlbb": "MLBB", "dota2": "Dota 2", "valorant": "Valorant"}
GAME_LONG = {"mlbb": "Mobile Legends: Bang Bang", "dota2": "Dota 2", "valorant": "Valorant"}
SOURCES = {"oneesports": "ONE Esports", "tiebreakertimes": "Tiebreaker Times", "gosugamers": "GosuGamers",
           "vlr": "VLR.gg"}
SEARCH_PARAMS = ("q", "mode", "game", "since", "until", "guides", "page")
MODES = {"full": "GGSearch", "bm25": "Plain BM25"}
EXAMPLES = ["RRQ roster change", "who won TI11", "latest Dota 2 roster changes", "MPL PH finals MVP",
            "Paper Rex Masters", "Blacklist International M3"]

# feature cards: what GGSearch does on top of plain BM25, each with a query that shows it.
# compare=True adds a link to the same query with plain BM25
HIGHLIGHTS = [
    {"title": "Team nicknames", "icon": "Aa",
     "text": "RRQ is Rex Regum Qeon, TI is The International. Both names find the same articles.",
     "query": "TI grand final", "compare": True},
    {"title": "Knows what's recent", "icon": "↑",
     "text": "Ask for the latest and newer articles move up. Other questions aren't affected.",
     "query": "latest Dota 2 roster changes", "compare": True},
    {"title": "Guesses the game", "icon": "◎",
     "text": "Team Falcons play MLBB and Dota 2. Mention TI, MPL or VCT and the other games drop down the list.",
     "query": "Falcons TI", "compare": True},
    {"title": "Headlines count more", "icon": "H",
     "text": "Words in the title weigh more than a passing mention deep in the article.",
     "query": "KarlTzy MVP", "compare": True},
    {"title": "Same story, one result", "icon": "≡",
     "text": "When several sites cover the same news, you get one result with the others folded under it.",
     "query": "OhMyV33nus MVP"},
    {"title": "Patch numbers", "icon": "#",
     "text": "Version numbers stay whole, so 7.39 doesn't match every patch ever released.",
     "query": "Dota 2 patch 7.39"},
]


def load_texts():
    texts = {}
    with open_data(ARTICLES) as f:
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


def page_window(page, pages, around=2):
    """Page numbers to show: always the first and last, a few around the current one,
    None where numbers are skipped. 1 … 4 5 [6] 7 8 … 40"""
    show = {1, pages, *range(page - around, page + around + 1)}
    out, last = [], 0
    for n in sorted(x for x in show if 1 <= x <= pages):
        if n > last + 1:
            out.append(None)
        out.append(n)
        last = n
    return out


def shade(label):
    """A fixed number from 0 to 14 for a card label, so a team's cards always look the same."""
    return zlib.crc32(label.encode()) % 15


def mix(queues, count):
    """First `count` items, taking one from each queue in turn and skipping empty queues."""
    turns = (i for turn in zip_longest(*queues) for i in turn if i is not None)
    return list(islice(turns, count))


def known_params(args):
    """Only our own search fields. url_for treats names like `endpoint` or `_method` specially,
    so passing on whatever is in the address would break on those."""
    return {k: args[k] for k in SEARCH_PARAMS if k in args}


def nice_date(iso):
    d = date.fromisoformat(iso[:10])
    return f"{d.day} {d.strftime('%b %Y')}"


def create_app():
    app = Flask(__name__)

    if not INDEX_PATH.exists() and not INDEX_PATH.with_name(INDEX_PATH.name + ".gz").exists():
        @app.route("/")
        def missing():
            return ("No index yet. Run: python -m ggsearch.clean && python -m ggsearch.dedup "
                    "&& python -m ggsearch.index"), 503
        return app

    index = Index.load()
    searchers = {mode: Searcher(index, RUNS[mode]) for mode in MODES}
    texts = load_texts()

    clusters = defaultdict(list)
    for n, doc in enumerate(index.docs):
        clusters[doc["cluster_id"]].append(n)

    # newest first, for the home page and game pages
    by_date = np.argsort(-index.date.astype("int64"), kind="stable")
    news_by_date = [n for n in by_date if index.docs[n]["kind"] == "news"]

    def card(n):
        doc = index.docs[n]
        text = texts.get(doc["id"], "")
        excerpt = text.split("\n")[0][:180]
        if len(text.split("\n")[0]) > 180:
            excerpt = excerpt[:excerpt.rfind(" ")] + " …"
        members = clusters[doc["cluster_id"]]
        return {**doc, "excerpt": excerpt, "also": len(members) - 1,
                "sites": len({index.docs[m]["source"] for m in members})}

    def latest_mixed(n_lead=6, n=8):
        """Home page: recent stories with a picture for the sliding highlights, then the newest
        news. Both take from each game in turn, so one busy site doesn't fill the whole section.
        The highlights skip vlr, because its image server refuses requests from our live site."""
        def take(count, skip=(), picture=False):
            queues = {g: [] for g in GAMES}
            for i in news_by_date:
                doc = index.docs[i]
                has_picture = doc["image"] and doc["source"] != "vlr"
                if i not in skip and (has_picture or not picture) and len(queues[doc["game"]]) < count:
                    queues[doc["game"]].append(i)
            return mix(queues.values(), count)

        lead = take(n_lead, picture=True)
        return [card(i) for i in lead], [card(i) for i in take(n, skip=lead)]

    def latest(game=None, n=6, offset=0, guides=False):
        pool = by_date if guides else news_by_date
        picked = [i for i in pool if game is None or index.docs[i]["game"] == game]
        return [card(i) for i in picked[offset:offset + n]], len(picked)

    # stories that more than one site covered, newest first
    big_stories = sorted(
        (members for members in clusters.values() if len({index.docs[m]["source"] for m in members}) > 1),
        key=lambda members: max(index.docs[m]["date"] for m in members), reverse=True,
    )

    stats = {
        "articles": len(index),
        "first": nice_date(str(index.date.min())),
        "last": nice_date(str(index.date.max())),
        "by_game": Counter(d["game"] for d in index.docs),
        "by_source": Counter(d["source"] for d in index.docs),
        "stories": len(big_stories),
    }

    app.jinja_env.filters["nice_date"] = nice_date
    app.jinja_env.globals["page_window"] = page_window
    app.jinja_env.filters["shade"] = shade
    # for page links: same search, different page, without empty params in the url
    app.jinja_env.filters["dict_update"] = lambda d, **kw: {
        k: v for k, v in {**d, **kw}.items() if v not in ("", None) and not (k == "mode" and v == "full")}

    @app.context_processor
    def shared():
        return {"games": GAMES, "game_long": GAME_LONG, "sources": SOURCES, "modes": MODES, "stats": stats}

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
        hits, total = searcher.search_page(q, k=PER_PAGE, offset=(page - 1) * PER_PAGE, game=game,
                                           since=since, until=until, guides=guides) if q else ([], 0)
        took = (time.perf_counter() - t0) * 1000
        pages = max(1, -(-total // PER_PAGE))

        words = searcher.highlight_terms(q) if q else set()
        for h in hits:
            h["snippet"] = snippet(texts.get(h["id"], ""), words)
            h["also"] = [index.docs[n] for n in clusters[h["cluster_id"]] if index.docs[n]["id"] != h["id"]]

        params = {"q": q, "mode": mode, "game": game or "", "since": since or "", "until": until or "",
                  "guides": "" if guides else "hide", "page": page}
        paging = {"page": page, "pages": pages, "total": total}
        return hits, params, paging, took, (explain(searcher, q, game) if q else [])

    @app.route("/")
    def home():
        if request.args.get("q"):
            # old links put the query on the home page
            return redirect(url_for("search", **known_params(request.args)))
        lead, top = latest_mixed()
        shown = {a["id"] for a in lead + top}
        rows = {g: [a for a in latest(game=g, n=8)[0] if a["id"] not in shown][:4] for g in GAMES}
        stories = [card(min(m, key=lambda i: index.docs[i]["date"])) for m in big_stories[:4]]
        return render_template("home.html", lead=lead, top=top, rows=rows, stories=stories,
                               examples=EXAMPLES, highlights=HIGHLIGHTS)

    @app.route("/search")
    def search():
        # the form sends every field, even empty ones; keep the address bar tidy
        if any(v == "" for v in request.args.values()):
            clean = {k: v for k, v in known_params(request.args).items() if v != ""}
            if clean.get("mode") == "full":
                del clean["mode"]
            return redirect(url_for("search", **clean))
        try:
            hits, params, paging, took, notes = run_search(request.args)
        except ValueError:
            return render_template("search.html", error="Dates should look like 2025-01-31.", params=request.args,
                                   hits=[], notes=[], paging={"page": 1, "pages": 1, "total": 0}, took=0), 400
        if not params["q"]:
            return redirect(url_for("home"))
        if paging["total"] and params["page"] > paging["pages"]:
            last = {k: v for k, v in {**params, "page": paging["pages"]}.items() if v and not (k == "mode" and v == "full")}
            return redirect(url_for("search", **last))
        return render_template("search.html", hits=hits, params=params, paging=paging, took=took,
                               notes=notes, error=None)

    @app.route("/game/<game>")
    def game_page(game):
        if game not in GAMES:
            abort(404)
        page = max(1, request.args.get("page", 1, type=int))
        guides = request.args.get("guides") == "show"
        items, total = latest(game=game, n=GRID_PAGE, offset=(page - 1) * GRID_PAGE, guides=guides)
        pages = max(1, -(-total // GRID_PAGE))
        if page > pages:
            return redirect(url_for("game_page", game=game, page=pages, guides="show" if guides else None))
        params = {"game": game, "guides": "show" if guides else ""}
        return render_template("game.html", game=game, items=items, total=total, guides=guides, params=params,
                               paging={"page": page, "pages": pages, "total": total})

    @app.route("/story/<cluster_id>")
    def story(cluster_id):
        members = clusters.get(cluster_id)
        if not members:
            abort(404)
        items = sorted((card(n) for n in members), key=lambda c: c["date"])
        return render_template("story.html", items=items)

    @app.route("/about")
    def about():
        return render_template("about.html", highlights=HIGHLIGHTS)

    @app.route("/api/search")
    def api_search():
        try:
            hits, params, paging, took, notes = run_search(request.args)
        except ValueError:
            return jsonify(error="bad date, use YYYY-MM-DD"), 400
        out = [{k: h[k] for k in ("id", "url", "title", "source", "game", "date", "score", "cluster_id")}
               | {"also": [a["url"] for a in h["also"]]} for h in hits]
        return jsonify(query=params, results=out, **paging, ms=round(took, 1), notes=notes)

    @app.route("/robots.txt")
    def robots():
        # search pages are endless for a crawler and cost us server time
        return "User-agent: *\nDisallow: /search\nDisallow: /api/\n", {"Content-Type": "text/plain"}

    @app.after_request
    def security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.errorhandler(404)
    def not_found(_):
        return render_template("message.html", title="Page not found",
                               text="That page doesn't exist. Try a search instead."), 404

    return app
