from ggsearch.dedup import UnionFind, jaccard, shingles, tokens


def test_tokens_lowercase_and_split():
    assert tokens("RRQ Hoshi, M5!") == ["rrq", "hoshi", "m5"]


def test_shingles_short_text_gives_one():
    assert shingles("only three words", k=5) == {"only three words"}


def test_jaccard():
    assert jaccard({1, 2}, {2, 3}) == 1 / 3
    assert jaccard(set(), set()) == 0.0


def test_union_find_groups():
    uf = UnionFind(4)
    uf.union(0, 1)
    uf.union(2, 3)
    groups = sorted(sorted(g) for g in uf.groups())
    assert groups == [[0, 1], [2, 3]]