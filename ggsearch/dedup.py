"""Group copies of the same story.

Two levels, both written back into data/processed/articles.jsonl:

dup_id      near-identical text, found with MinHash + LSH on word 5-shingles.
            In our data this is mostly templated posts (giveaways, ticket
            promos, "Day 3 schedule" pages), not cross-site copies.

cluster_id  same story, possibly reworded by another site. Near-duplicates,
            plus pairs from *different* sources about the same game, published
            within STORY_DAYS of each other, sharing at least STORY_SIM of
            their key words (title + start of the article).

The earliest article in each cluster is its representative (is_rep = true);
search results can show that one and fold the rest under it.

    python -m ggsearch.dedup
"""
import json
import re
from collections import defaultdict
from datetime import date
from pathlib import Path

from datasketch import MinHash, MinHashLSH

ROOT = Path(__file__).resolve().parents[1]
ARTICLES = ROOT / "data" / "processed" / "articles.jsonl"

NUM_PERM = 128
SHINGLE = 5
DUP_SIM = 0.5

STORY_DAYS = 2
STORY_SIM = 0.25
STORY_CHARS = 1500  # the lede carries the story; the rest is mostly background

STOPWORDS = set("""
a an and or but of to in on for at by with from as into over after before about
is are was were be been being it its this that these those their they his her he
she we our you your will can has have had not up out more most new how why what
who vs v first last one two three
""".split())


class UnionFind:
    def __init__(self, n):
        self.parent = list(range(n))

    def find(self, i):
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def union(self, i, j):
        self.parent[self.find(i)] = self.find(j)

    def groups(self):
        out = defaultdict(list)
        for i in range(len(self.parent)):
            out[self.find(i)].append(i)
        return list(out.values())


def tokens(text):
    return re.findall(r"\w+", text.lower())


def shingles(text, k=SHINGLE):
    toks = tokens(text)
    return {" ".join(toks[i:i + k]) for i in range(max(1, len(toks) - k + 1))}


def key_words(art):
    text = art["title"] + " " + art["text"][:STORY_CHARS]
    return {w for w in tokens(text) if len(w) > 1 and w not in STOPWORDS}


def jaccard(a, b):
    return len(a & b) / len(a | b) if a or b else 0.0


def day_number(art):
    return date.fromisoformat(art["date"][:10]).toordinal()


def near_duplicate_pairs(arts):
    lsh = MinHashLSH(threshold=DUP_SIM, num_perm=NUM_PERM)
    hashes = []
    for i, art in enumerate(arts):
        m = MinHash(num_perm=NUM_PERM)
        for s in shingles(art["title"] + " " + art["text"]):
            m.update(s.encode("utf8"))
        lsh.insert(i, m)
        hashes.append(m)

    pairs = set()
    for i, m in enumerate(hashes):
        for j in lsh.query(m):
            # LSH gives candidates; check the estimated similarity before trusting them
            if j > i and m.jaccard(hashes[j]) >= DUP_SIM:
                pairs.add((i, j))
    return pairs


def same_story_pairs(arts):
    words = [key_words(a) for a in arts]
    by_day = defaultdict(list)
    for i, art in enumerate(arts):
        by_day[(art["game"], day_number(art))].append(i)

    pairs = set()
    for i, art in enumerate(arts):
        d = day_number(art)
        for offset in range(STORY_DAYS + 1):
            for j in by_day.get((art["game"], d + offset), []):
                if j <= i and offset == 0:
                    continue
                if arts[j]["source"] == art["source"]:
                    continue  # same site, same day is a follow-up, not a copy
                if jaccard(words[i], words[j]) >= STORY_SIM:
                    pairs.add((min(i, j), max(i, j)))
    return pairs


def representative(arts, members):
    # earliest one is most likely the original; ties go to the longer article
    return min(members, key=lambda i: (arts[i]["date"], -arts[i]["words"]))


def assign_groups(arts, pairs, field, rep_field=None):
    """Connected pairs become one group; every member gets the representative's id."""
    uf = UnionFind(len(arts))
    for i, j in pairs:
        uf.union(i, j)
    for members in uf.groups():
        rep = representative(arts, members)
        for i in members:
            arts[i][field] = arts[rep]["id"]
            if rep_field:
                arts[i][rep_field] = i == rep


def dedup(arts):
    dup_pairs = near_duplicate_pairs(arts)
    story_pairs = same_story_pairs(arts)
    assign_groups(arts, dup_pairs, "dup_id")
    assign_groups(arts, dup_pairs | story_pairs, "cluster_id", rep_field="is_rep")
    return dup_pairs, story_pairs


def main():
    with open(ARTICLES, encoding="utf8") as f:
        arts = [json.loads(line) for line in f]

    dup_pairs, story_pairs = dedup(arts)

    with open(ARTICLES, "w", encoding="utf8") as f:
        for art in arts:
            f.write(json.dumps(art, ensure_ascii=False) + "\n")

    sizes = defaultdict(int)
    for art in arts:
        sizes[art["cluster_id"]] += 1
    multi = {c: n for c, n in sizes.items() if n > 1}
    in_multi = sum(multi.values())

    print(f"{len(arts)} articles")
    print(f"  near-duplicate pairs: {len(dup_pairs)}")
    print(f"  same-story pairs across sources: {len(story_pairs)}")
    print(f"  {len(sizes)} stories, {len(multi)} with more than one article")
    print(f"  {in_multi} articles ({in_multi / len(arts):.1%}) are in a multi-article story")


if __name__ == "__main__":
    main()
