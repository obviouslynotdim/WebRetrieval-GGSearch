import pytest

from ggsearch.aliases import Aliases
from ggsearch.index import Index
from ggsearch.search import RUNS, Searcher, is_recent_query
from ggsearch.text import tokenize

ALIASES = Aliases([
    ("rrq", "any", ["rex regum qeon"]),
    ("ti", "dota2", ["the international"]),
    ("onic", "mlbb", ["onic ph", "fnatic onic ph"]),
    ("fnatic", "any", ["fnc"]),
    ("vct", "valorant", ["valorant champions tour"]),
])


def test_alias_phrases_become_one_token():
    assert tokenize("Rex Regum Qeon signs a jungler", ALIASES) == ["rrq", "signs", "jungler"]
    assert tokenize("RRQ signs a jungler", ALIASES) == ["rrq", "signs", "jungler"]
    # matched before stopwords go, so "the" in "The International" still counts
    assert tokenize("Who won The International?", ALIASES) == ["won", "ti"]


def test_longest_alias_wins():
    assert tokenize("Fnatic ONIC PH sweep", ALIASES) == ["onic", "sweep"]
    assert tokenize("Fnatic sweep", ALIASES) == ["fnatic", "sweep"]
    assert tokenize("FNC sweep", ALIASES) == ["fnatic", "sweep"]


def test_numbered_ti_also_matches_ti():
    assert tokenize("TI12 grand final", ALIASES) == ["ti12", "ti", "grand", "final"]


def test_game_hint():
    assert ALIASES.game_hint(["ti", "winner"]) == "dota2"
    assert ALIASES.game_hint(["vct", "result"]) == "valorant"
    assert ALIASES.game_hint(["m5", "champion"]) == "mlbb"
    assert ALIASES.game_hint(["rrq", "roster"]) is None           # rrq plays several games
    assert ALIASES.game_hint(["ti", "vct"]) is None                # mixed, don't guess


def test_recent_query_detection():
    assert is_recent_query("latest Dota 2 roster changes")
    assert is_recent_query("who won last night")
    assert not is_recent_query("who won TI 2023")
    assert not is_recent_query("lastly")


def article(n, title, text, game="mlbb", date="2024-01-01T00:00:00Z"):
    return {"id": f"d{n}", "url": f"https://x/{n}", "title": title, "text": text, "source": "test",
            "game": game, "kind": "news", "date": date, "cluster_id": f"d{n}", "is_rep": True}


@pytest.fixture
def index():
    return Index.build([
        article(0, "Rex Regum Qeon sign new jungler", "The team announced a jungler for MPL ID.",
                date="2024-03-01T00:00:00Z"),
        article(1, "RRQ news", "RRQ talk about their jungler roster plans.", date="2024-03-02T00:00:00Z"),
        article(2, "Roster change at RRQ", "RRQ roster change confirmed.", date="2020-01-01T00:00:00Z"),
        article(3, "Roster change at RRQ", "RRQ roster change confirmed.", date="2024-06-01T00:00:00Z"),
        article(4, "Liquid win the grand final", "Team Liquid won.", game="dota2", date="2024-01-01T00:00:00Z"),
        article(5, "Liquid win the grand final", "Team Liquid won.", game="valorant", date="2024-01-01T00:00:00Z"),
    ], aliases=ALIASES)


def ids(hits):
    return [h["id"] for h in hits]


def test_aliases_find_full_team_name(index):
    # d0 only ever says "Rex Regum Qeon"
    assert "d0" not in ids(Searcher(index, RUNS["bm25"]).search("rrq"))
    assert "d0" in ids(Searcher(index, RUNS["alias"]).search("rrq"))


def test_title_boost_prefers_headline_match(index):
    # d0 and d1 both mention a jungler once; only d0 has it in the title
    hits = ids(Searcher(index, RUNS["title"]).search("jungler"))
    assert hits[0] == "d0"


def test_freshness_only_for_recent_queries(index):
    fresh = Searcher(index, RUNS["fresh"])
    assert ids(fresh.search("latest rrq roster change"))[0] == "d3"
    # same text, no recency words: both score the same and the older one isn't pushed down
    plain = fresh.search("rrq roster change")
    assert {h["id"] for h in plain[:2]} == {"d2", "d3"}
    assert plain[0]["score"] == pytest.approx(plain[1]["score"])


def test_freshness_always(index):
    assert ids(Searcher(index, RUNS["fresh_always"]).search("rrq roster change"))[0] == "d3"


def test_recent_words_are_not_searched(index):
    terms, recent = Searcher(index, RUNS["fresh"]).query_terms("latest rrq news")
    assert recent and terms == ["rrq", "news"]


def test_game_hint_ranks_other_games_lower(index):
    s = Searcher(index, RUNS["game"])
    assert ids(s.search("liquid grand final dota"))[0] == "d4"
    assert ids(s.search("liquid grand final valorant"))[0] == "d5"


def test_full_run_works(index):
    assert Searcher(index, RUNS["full"]).search("rrq jungler")
