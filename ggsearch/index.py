"""Inverted index over the cleaned articles.

Fields:
  title        just the headline (for the title boost)
  all          headline + article text (what plain BM25 searches)
  title+alias  same two, but tokenized with the nickname list, so
  all+alias    "Rex Regum Qeon" and "RRQ" are the same token

Keeping both versions lets us compare with and without nicknames on the
same index. Each field maps term -> (doc numbers, term counts) as numpy
arrays, plus the length of every document in that field. Saved with pickle.

    python -m ggsearch.index
"""
import gzip
import json
import pickle
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from ggsearch.aliases import Aliases
from ggsearch.text import tokenize

ROOT = Path(__file__).resolve().parents[1]
ARTICLES = ROOT / "data" / "processed" / "articles.jsonl"
INDEX_PATH = ROOT / "data" / "index" / "bm25.pkl"

FIELDS = ("title", "all", "title+alias", "all+alias")
META = ("id", "url", "title", "source", "game", "kind", "date", "cluster_id", "is_rep", "image", "logo", "label")


def open_data(path):
    """Open a data file for reading, or its .gz copy (the deployed site ships compressed data)."""
    packed = path.with_name(path.name + ".gz")
    return open(path, "rb") if path.exists() or not packed.exists() else gzip.open(packed, "rb")


class Index:
    def __init__(self, docs, postings, lengths, aliases):
        self.docs = docs            # list of article metadata, position = doc number
        self.postings = postings    # field -> term -> (doc numbers, counts)
        self.lengths = lengths      # field -> np.array of token counts per doc
        self.aliases = aliases      # the nickname list the +alias fields were built with
        self.avg_length = {f: float(lengths[f].mean()) if len(docs) else 0.0 for f in lengths}

        # columns for fast filtering in search
        self.game = np.array([d["game"] for d in docs], dtype=object)
        self.kind = np.array([d["kind"] for d in docs], dtype=object)
        self.date = np.array([d["date"][:10] for d in docs], dtype="datetime64[D]")

    def __len__(self):
        return len(self.docs)

    def doc_freq(self, field, term):
        p = self.postings[field].get(term)
        return 0 if p is None else len(p[0])

    @classmethod
    def build(cls, articles, aliases=None):
        aliases = aliases or Aliases.load()
        docs = []
        raw = {f: defaultdict(lambda: ([], [])) for f in FIELDS}
        lengths = {f: [] for f in FIELDS}

        for n, art in enumerate(articles):
            docs.append({k: art.get(k) for k in META})
            title = tokenize(art["title"])
            title_a = tokenize(art["title"], aliases)
            fields = {
                "title": title,
                "all": title + tokenize(art["text"]),
                "title+alias": title_a,
                "all+alias": title_a + tokenize(art["text"], aliases),
            }
            for field, toks in fields.items():
                lengths[field].append(len(toks))
                for term, count in Counter(toks).items():
                    ids, counts = raw[field][term]
                    ids.append(n)
                    counts.append(count)

        postings = {
            f: {t: (np.array(ids, dtype=np.int32), np.array(c, dtype=np.int32)) for t, (ids, c) in terms.items()}
            for f, terms in raw.items()
        }
        lengths = {f: np.array(v, dtype=np.int32) for f, v in lengths.items()}
        return cls(docs, postings, lengths, aliases)

    def save(self, path=INDEX_PATH):
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as f:
            pickle.dump((self.docs, self.postings, self.lengths, self.aliases), f, protocol=pickle.HIGHEST_PROTOCOL)

    @classmethod
    def load(cls, path=INDEX_PATH):
        with open_data(path) as f:
            return cls(*pickle.load(f))


def main():
    with open(ARTICLES, encoding="utf8") as f:
        articles = [json.loads(line) for line in f]

    index = Index.build(articles)
    index.save()

    size_mb = INDEX_PATH.stat().st_size / 1e6
    print(f"indexed {len(index)} articles -> {INDEX_PATH.relative_to(ROOT)} ({size_mb:.0f} MB)")
    for field in FIELDS:
        print(f"  {field}: {len(index.postings[field])} terms, avg length {index.avg_length[field]:.0f} tokens")


if __name__ == "__main__":
    main()
