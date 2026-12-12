"""BM25 search over the index.

    python -m ggsearch.search "rrq roster change"
    python -m ggsearch.search "grand final" --game dota2 --since 2024-01-01
"""
import argparse

import numpy as np

from ggsearch.index import Index
from ggsearch.text import tokenize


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


class Searcher:
    def __init__(self, index=None, scorer=None):
        self.index = index or Index.load()
        self.scorer = scorer or BM25(self.index)

    def search(self, query, k=10, game=None, since=None, until=None, guides=True, collapse=True):
        """Top k articles for the query.

        game          "mlbb", "dota2" or "valorant"
        since, until  "YYYY-MM-DD", inclusive
        guides        include articles marked as guides
        collapse      show one article per story (cluster_id)
        """
        terms = tokenize(query)
        if not terms:
            return []

        scores = self.scorer.scores(terms)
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

        hits, seen = [], set()
        for n in candidates:
            doc = self.index.docs[n]
            if collapse:
                if doc["cluster_id"] in seen:
                    continue
                seen.add(doc["cluster_id"])
            hits.append({**doc, "score": float(scores[n])})
            if len(hits) == k:
                break
        return hits


def main():
    parser = argparse.ArgumentParser(description="Search GGSearch from the terminal")
    parser.add_argument("query")
    parser.add_argument("-k", type=int, default=10)
    parser.add_argument("--game", choices=["mlbb", "dota2", "valorant"])
    parser.add_argument("--since")
    parser.add_argument("--until")
    parser.add_argument("--no-guides", action="store_true")
    parser.add_argument("--no-collapse", action="store_true")
    args = parser.parse_args()

    searcher = Searcher()
    hits = searcher.search(args.query, k=args.k, game=args.game, since=args.since, until=args.until,
                           guides=not args.no_guides, collapse=not args.no_collapse)
    if not hits:
        print("no results")
    for rank, h in enumerate(hits, 1):
        print(f"{rank:>2}. {h['score']:6.2f}  {h['date'][:10]}  [{h['source']}/{h['game']}] {h['title']}")
        print(f"              {h['url']}")


if __name__ == "__main__":
    main()
