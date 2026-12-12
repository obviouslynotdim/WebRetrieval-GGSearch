import pytest

from ggsearch.index import Index
from ggsearch.search import BM25, Searcher
from ggsearch.text import tokenize


def test_tokenize():
    assert tokenize("Sibol’s KarlTzy wins the M5 World Championship!") == [
        "sibol", "karltzy", "wins", "m5", "world", "championship"]
    assert tokenize("Ngô “crazyguy” Công Anh") == ["ngo", "crazyguy", "cong", "anh"]
    assert tokenize("Dota 2 TI12 vs. AP.Bren") == ["dota", "2", "ti12", "vs", "ap", "bren"]
    assert tokenize("the of and") == []
    assert tokenize("Dota 2 patch 7.39e notes, version 7.39") == ["dota", "2", "patch", "7.39", "notes", "version", "7.39"]
    assert tokenize("Arcane 2.0 bundle, US$8,489,501") == ["arcane", "2.0", "bundle", "us", "8", "489", "501"]


def article(n, title, text, game="mlbb", date="2024-01-01T00:00:00Z", kind="news", cluster=None):
    return {"id": f"d{n}", "url": f"https://x/{n}", "title": title, "text": text, "source": "test",
            "game": game, "kind": kind, "date": date, "cluster_id": cluster or f"d{n}", "is_rep": True}


@pytest.fixture
def searcher():
    arts = [
        article(0, "RRQ sign new jungler", "RRQ Hoshi announced a new jungler for MPL ID."),
        article(1, "Falcons sweep TNC", "Team Falcons swept TNC in MPL PH week three."),
        article(2, "Liquid win VCT EMEA", "Team Liquid won the VCT EMEA final.", game="valorant",
                date="2023-05-29T00:00:00Z"),
        article(3, "Liquid win Lima Major", "Team Liquid won the Lima Major in Dota.", game="dota2",
                date="2023-03-06T00:00:00Z"),
        article(4, "Best Ling build guide", "Ling jungler build and emblem for MPL.", kind="guide"),
        article(5, "RRQ jungler signing confirmed", "RRQ confirmed the jungler signing for MPL ID.",
                cluster="d0"),
    ]
    return Searcher(Index.build(arts))


def ids(hits):
    return [h["id"] for h in hits]


def test_matching_doc_ranks_first(searcher):
    assert ids(searcher.search("falcons tnc"))[0] == "d1"


def test_no_match_and_stopword_only_query(searcher):
    assert searcher.search("blacklist") == []
    assert searcher.search("the and of") == []


def test_rare_term_beats_common_term(searcher):
    index = searcher.index
    bm25 = BM25(index)
    # "liquid" is in 2 docs, "lima" in 1
    assert bm25.idf("lima") > bm25.idf("liquid")


def test_shorter_doc_wins_on_equal_tf():
    arts = [
        article(0, "x", "jungler " + "filler words here " * 30),
        article(1, "x", "jungler short"),
    ]
    s = Searcher(Index.build(arts))
    assert ids(s.search("jungler")) == ["d1", "d0"]


def test_game_and_date_filters(searcher):
    assert ids(searcher.search("liquid", game="dota2")) == ["d3"]
    assert ids(searcher.search("liquid", since="2023-04-01")) == ["d2"]
    assert ids(searcher.search("liquid", until="2023-04-01")) == ["d3"]


def test_guides_can_be_excluded(searcher):
    assert "d4" in ids(searcher.search("jungler"))
    assert "d4" not in ids(searcher.search("jungler", guides=False))


def test_collapse_shows_one_article_per_story(searcher):
    collapsed = ids(searcher.search("rrq jungler"))
    assert len({"d0", "d5"} & set(collapsed)) == 1
    assert {"d0", "d5"} <= set(ids(searcher.search("rrq jungler", collapse=False)))


def test_save_and_load_roundtrip(searcher, tmp_path):
    path = tmp_path / "index.pkl"
    searcher.index.save(path)
    loaded = Searcher(Index.load(path))
    assert ids(loaded.search("rrq jungler")) == ids(searcher.search("rrq jungler"))


def test_search_page_counts_and_pages(searcher):
    everything, total = searcher.search_page("rrq jungler liquid falcons", k=100)
    assert total == len(everything)
    first, total1 = searcher.search_page("rrq jungler liquid falcons", k=2)
    second, total2 = searcher.search_page("rrq jungler liquid falcons", k=2, offset=2)
    assert total1 == total2 == total
    assert ids(first + second) == ids(everything)[:4]
    # collapse counts stories, not articles
    _, uncollapsed = searcher.search_page("rrq jungler", k=100, collapse=False)
    _, collapsed = searcher.search_page("rrq jungler", k=100)
    assert uncollapsed == collapsed + 1
