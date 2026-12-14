import pytest

from app import create_app, mix, snippet
from ggsearch.index import INDEX_PATH


def test_snippet_picks_paragraph_with_most_query_words():
    text = "Intro about the season.\nRRQ beat ONIC in the grand final.\nOther news."
    assert str(snippet(text, {"grand", "final"})) == "RRQ beat ONIC in the <mark>grand</mark> <mark>final</mark>."


def test_snippet_escapes_html():
    out = str(snippet("<script>alert(1)</script> RRQ won", {"rrq"}))
    assert "<script>" not in out
    assert "&lt;script&gt;" in out
    assert "<mark>RRQ</mark>" in out


def test_snippet_highlights_alias_phrases_and_is_case_insensitive():
    out = str(snippet("Winners of The International get the Aegis.", {"the international"}))
    assert "<mark>The International</mark>" in out


def test_long_paragraph_is_cut_around_first_match():
    text = "word " * 200 + "Falcons win " + "word " * 200
    out = str(snippet(text, {"falcons"}, length=100))
    assert "<mark>Falcons</mark>" in out
    assert out.startswith("… ") and out.endswith(" …")
    assert len(out) < 160


def test_empty_text():
    assert snippet("", {"x"}) == ""


def test_mix_takes_turns_and_skips_empty_queues():
    assert mix([[0, 1, 2], [10], []], 4) == [0, 10, 1, 2]
    assert mix([[0, 1], [10, 11], [20, 21]], 4) == [0, 10, 20, 1]


@pytest.fixture(scope="module")
def client():
    if not INDEX_PATH.exists():
        pytest.skip("needs the index, see 'Get the data' in README.md")
    return create_app().test_client()


def test_odd_params_dont_crash(client):
    # these names mean something to url_for, so they mustn't be passed on to it
    for url in ("/?q=x&endpoint=home", "/?q=x&_method=POST", "/search?q=x&game=&endpoint=home",
                "/search?q=&_method=DELETE"):
        r = client.get(url)
        assert r.status_code == 302, url
        assert "endpoint" not in r.headers["Location"] and "_method" not in r.headers["Location"]


def test_robots_and_headers(client):
    r = client.get("/robots.txt")
    assert "Disallow: /search" in r.get_data(as_text=True)
    assert r.headers["X-Content-Type-Options"] == "nosniff"


def test_home_highlights_have_pictures_and_skip_vlr(client):
    page = client.get("/").get_data(as_text=True)
    slider = page.split('class="slider', 1)[1].split("</section>", 1)[0]
    highlights = slider.split('class="card news big"')[1:7]
    assert len(highlights) == 6
    for card in highlights:
        assert "<img src=" in card.split("</article>")[0]
        assert "vlr.gg" not in card.split("</article>")[0]
