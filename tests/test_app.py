from app import snippet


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
