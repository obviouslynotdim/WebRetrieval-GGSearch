"""Search: BM25 plus our esports tweaks, each one switchable.

    python -m ggsearch.search "rrq roster change"
    python -m ggsearch.search "latest dota 2 roster changes" --run bm25
    python -m ggsearch.search "grand final" --game dota2 --since 2024-01-01

The tweaks (see Config):
  aliases     match team/tournament nicknames ("TI" = "The International")
  title       extra score when query words are in the headline
  freshness   when the query asks for something recent ("latest", "last night"),
              newer articles get a boost and those words aren't searched for
  game hint   a query that's clearly about one game (mentions "dota", "MPL",
              "VCT"...) ranks the other games lower

RUNS holds the combinations we compare in the evaluation.
"""
import argparse
import re
from dataclasses import dataclass, replace

import numpy as np

from ggsearch.index import Index
from ggsearch.text import STOPWORDS, TOKEN, normalize, tokenize

RECENT = re.compile(
    r"\b(latest|recent|recently|newest|today|tonight|yesterday|now|current|currently|upcoming"
    r"|last night|this week|this weekend|this season|this year)\b"
)


@dataclass(frozen=True)
class Config:
    aliases: bool = True
    title_weight: float = 0.5       # 0 turns the title boost off
    freshness: str = "auto"         # "off", "auto" (only for recent-sounding queries) or "always"
    half_life_days: float = 365     # an article this old gets half the freshness boost
    freshness_weight: float = 2.0   # brand new article: score x (1 + this)
    game_hint: bool = True
    game_hint_penalty: float = 0.5  # other games' scores are multiplied by this
    k1: float = 1.2
    b: float = 0.75


OFF = Config(aliases=False, title_weight=0, freshness="off", game_hint=False)
RUNS = {
    "bm25": OFF,
    "alias": replace(OFF, aliases=True),
    "title": replace(OFF, title_weight=0.5),
    "fresh": replace(OFF, freshness="auto"),
    "fresh_always": replace(OFF, freshness="always"),
    "game": replace(OFF, aliases=True, game_hint=True),
    "full": Config(),
}


class BM25:
    """Okapi BM25 on one field of the index.

    idf uses the +1 form (as in Lucene) so very common terms never go negative.
    """

    def __init__(self, index, field="all", k1=1.2, b=0.75):
        self.index = index
        self.field = field
        self.k1 = k1
        self.b = b

    def idf(self, term):
        n = len(self.index)
        df = self.index.doc_freq(self.field, term)
        return np.log(1 + (n - df + 0.5) / (df + 0.5))

    def scores(self, terms):
        """Score of every document for the given query terms (array, one per doc)."""
        index, k1, b = self.index, self.k1, self.b
        lengths = index.lengths[self.field]
        avg = index.avg_length[self.field]
        scores = np.zeros(len(index))

        for term in set(terms):
            posting = index.postings[self.field].get(term)
            if posting is None:
                continue
            ids, tf = posting
            norm = k1 * (1 - b + b * lengths[ids] / avg)
            scores[ids] += self.idf(term) * tf * (k1 + 1) / (tf + norm)
        return scores


def is_recent_query(query):
    return bool(RECENT.search(normalize(query)))


class Searcher:
    def __init__(self, index=None, config=Config()):
        self.index = index if index is not None else Index.load()
        self.config = config
        suffix = "+alias" if config.aliases else ""
        self.body = BM25(self.index, "all" + suffix, config.k1, config.b)
        self.title = BM25(self.index, "title" + suffix, config.k1, config.b)
        # "now" for a dataset that isn't live: the newest article we have
        self.today = self.index.date.max() if len(self.index) else np.datetime64("today")

    def query_terms(self, query):
        cfg = self.config
        text = query
        recent = cfg.freshness != "off" and is_recent_query(query)
        if recent:
            # "latest" etc. say *when*, not *what*; searching for them just adds noise
            text = RECENT.sub(" ", normalize(query))
        terms = tokenize(text, self.index.aliases if cfg.aliases else None)
        return terms, recent

    def scores(self, query, game=None):
        cfg = self.config
        terms, recent = self.query_terms(query)
        if not terms:
            return np.zeros(len(self.index)), terms

        scores = self.body.scores(terms)
        if cfg.title_weight:
            scores += cfg.title_weight * self.title.scores(terms)

        if cfg.game_hint and not game:
            hinted = self.index.aliases.game_hint(terms)
            if hinted:
                scores[self.index.game != hinted] *= cfg.game_hint_penalty

        if cfg.freshness == "always" or (cfg.freshness == "auto" and recent):
            age = (self.today - self.index.date).astype(float)
            scores *= 1 + cfg.freshness_weight * 0.5 ** (np.maximum(age, 0) / cfg.half_life_days)

        return scores, terms

    def search(self, query, k=10, game=None, since=None, until=None, guides=True, collapse=True, offset=0):
        """Top k articles for the query (after skipping `offset`).

        game          "mlbb", "dota2" or "valorant"
        since, until  "YYYY-MM-DD", inclusive
        guides        include articles marked as guides
        collapse      show one article per story (cluster_id)
        """
        hits, _ = self.search_page(query, k=k, offset=offset, game=game, since=since, until=until,
                                   guides=guides, collapse=collapse)
        return hits

    def search_page(self, query, k=10, offset=0, game=None, since=None, until=None, guides=True, collapse=True):
        """Like search(), but also returns how many results there are in total (for page numbers)."""
        ranked, scores = self.ranked(query, game, since, until, guides, collapse)
        hits = [{**self.index.docs[n], "score": float(scores[n])} for n in ranked[offset:offset + k]]
        return hits, len(ranked)

    def ranked(self, query, game=None, since=None, until=None, guides=True, collapse=True):
        """Every matching doc number, best first (one per story if collapse), and the scores."""
        scores, terms = self.scores(query, game)
        if not terms:
            return [], scores

        keep = scores > 0
        if game:
            keep &= self.index.game == game
        if since:
            keep &= self.index.date >= np.datetime64(since)
        if until:
            keep &= self.index.date <= np.datetime64(until)
        if not guides:
            keep &= self.index.kind != "guide"

        candidates = np.flatnonzero(keep)
        candidates = candidates[np.argsort(-scores[candidates], kind="stable")]

        if not collapse:
            return candidates.tolist(), scores
        ranked, seen = [], set()
        for n in candidates:
            cluster = self.index.docs[n]["cluster_id"]
            if cluster not in seen:
                seen.add(cluster)
                ranked.append(n)
        return ranked, scores

    def highlight_terms(self, query):
        """Plain words to highlight in snippets (aliases expanded back to their names)."""
        words = {t for t in TOKEN.findall(normalize(query)) if t not in STOPWORDS}
        if self.config.aliases:
            terms, _ = self.query_terms(query)
            for phrase, canonical in self.index.aliases.phrases.items():
                if canonical in terms:
                    words.add(" ".join(phrase))
        return words


def main():
    parser = argparse.ArgumentParser(description="Search GGSearch from the terminal")
    parser.add_argument("query")
    parser.add_argument("-k", type=int, default=10)
    parser.add_argument("--run", choices=list(RUNS), default="full")
    parser.add_argument("--game", choices=["mlbb", "dota2", "valorant"])
    parser.add_argument("--since")
    parser.add_argument("--until")
    parser.add_argument("--no-guides", action="store_true")
    parser.add_argument("--no-collapse", action="store_true")
    args = parser.parse_args()

    searcher = Searcher(config=RUNS[args.run])
    hits = searcher.search(args.query, k=args.k, game=args.game, since=args.since, until=args.until,
                           guides=not args.no_guides, collapse=not args.no_collapse)
    if not hits:
        print("no results")
    for rank, h in enumerate(hits, 1):
        print(f"{rank:>2}. {h['score']:6.2f}  {h['date'][:10]}  [{h['source']}/{h['game']}] {h['title']}")
        print(f"              {h['url']}")


if __name__ == "__main__":
    main()
