from ggsearch.clean import card_label, clean_row, first_image, html_to_text, parse_date, team_logo, url_key


def test_paragraphs_one_per_line():
    html = "<p>First   paragraph.</p>\n<h2>Heading</h2><p>Second <strong>one</strong>.</p>"
    assert html_to_text(html) == "First paragraph.\nHeading\nSecond one."


def test_nested_blocks_not_doubled():
    assert html_to_text("<ul><li><p>only once</p></li></ul>") == "only once"


def test_table_rows_kept():
    html = "<table><tr><th>Team</th><th>Score</th></tr><tr><td>RRQ</td><td>3</td></tr></table>"
    assert html_to_text(html) == "Team | Score\nRRQ | 3"


def test_drops_boilerplate_and_captions():
    html = (
        "<p>By: Some Writer</p>"
        "<p>Real sentence about the match.</p>"
        "<figure><img src='x.jpg'><figcaption>caption text</figcaption></figure>"
        "<p>Sacy with the trophy. (Photo by Colin Young-Wolff/Riot Games)</p>"
        "<p>READ MORE: another article</p>"
        "<script>var x = 1;</script>"
    )
    assert html_to_text(html) == "Real sentence about the match."


def test_drops_vlr_hover_card():
    html = (
        '<p>joining a new-look <span class="team"><a href="/team/14/t1">T1</a>'
        '<span class="wf-hover-card mod-article">T1 Korea Rank #2 stax TenZ</span></span>'
        " as its head coach.</p>"
    )
    assert html_to_text(html) == "joining a new-look T1 as its head coach."


def test_empty_html():
    assert html_to_text("") == ""
    assert html_to_text(None) == ""


def test_parse_date_formats():
    assert parse_date("2026-09-30T15:06:15Z") == "2026-09-30T15:06:15Z"
    assert parse_date("2026-12-12T12:39:22+07:00") == "2026-12-12T05:39:22Z"
    assert parse_date("2026-08-01T15:55:00.0000000+00:00") == "2026-08-01T15:55:00Z"
    assert parse_date("not a date") is None
    assert parse_date(None) is None


def test_url_key_ignores_www_slash_and_query():
    assert url_key("https://www.vlr.gg/123/some-news/?utm=x") == url_key("https://vlr.gg/123/some-news")


def test_clean_row_falls_back_to_text_and_flags_guides():
    row = {
        "url": "https://www.gosugamers.net/mobile-legends/news/1-x",
        "source": "gosugamers",
        "game": "mlbb",
        "title": "Mobile Legends Ling guide: best build and combos",
        "date": "2026-01-01T00:00:00Z",
        "html": None,
        "text": "Some   body text.",
    }
    art = clean_row(row)
    assert art["text"] == "Some body text."
    assert art["kind"] == "guide"
    assert art["words"] == 3


def test_drops_related_article_links():
    html = (
        "<p>PSG.LGD won their lower bracket series.</p>"
        '<ul class="is-style-cross-linking-list-style"><li><a href="/x">MATUMBAMAN on retiring after TI11</a></li></ul>'
        '<p><a href="/y">TI11 tickets sold out within minutes, scalpers mark up prices</a></p>'
        '<ul><li><a href="/team/liquid">Team Liquid</a></li></ul>'
        '<p>He said <a href="/z">PSG.LGD won their lower bracket series 2-1</a> against beastcoast.</p>'
    )
    assert html_to_text(html) == (
        "PSG.LGD won their lower bracket series.\n"
        "Team Liquid\n"
        "He said PSG.LGD won their lower bracket series 2-1 against beastcoast."
    )


def test_first_image():
    html = (
        '<p>text</p><img src="data:image/gif;base64,xx"><img src="/x/flag-ph.png">'
        '<span class="wf-hover-card"><img src="//owcdn.net/team-logo.png"></span>'
        '<figure><img src="//owcdn.net/img/photo.jpg"></figure><img src="https://b/second.jpg">'
    )
    assert first_image(html) == "https://owcdn.net/img/photo.jpg"
    assert first_image('<img src="https://static.gosugamers.net/a/b.webp?w=100">') == "https://static.gosugamers.net/a/b.webp"
    assert first_image("<p>no pictures</p>") is None
    banner = '<a href="https://t.me/GosuGamersDota2"><img src="https://s/banner.png"></a><img src="https://s/photo.jpg">'
    assert first_image(banner) == "https://s/photo.jpg"
    tweet = '<img src="https://pbs.twimg.com/profile_images/1/a_normal.jpg">'
    assert first_image(tweet) is None  # the tweet author's face, not a photo
    assert first_image(None) is None


def test_team_logo():
    def card(name, src):
        return (f'<a href="/team/1/x">{name}</a><span class="wf-hover-card"><a href="/team/1/x"><img src="{src}">'
                f'<span class="text-of">{name}</span></a></span>')
    html = "<p>" + card("T1", "//owcdn.net/t1.png") + card("Paper Rex", "//owcdn.net/prx.png") + "</p>"
    assert team_logo(html, "Paper Rex sign a new coach") == "https://owcdn.net/prx.png"
    assert team_logo(html, "Playoff draw revealed") is None  # about several teams, so no single logo
    assert team_logo(card("T1", "//owcdn.net/t1.png"), "Roster news") == "https://owcdn.net/t1.png"
    short = card("BIG", "//owcdn.net/big.png") + card("G2 Esports", "//owcdn.net/g2.png") + card("EDward Gaming", "//owcdn.net/edg.png")
    assert team_logo(short, "New-look G2 gets a big win") == "https://owcdn.net/g2.png"
    assert team_logo(short, "EDG beat G2") == "https://owcdn.net/edg.png"
    assert team_logo(card("New Team", "/img/vlr/tmp/vlr.png")) is None
    assert team_logo("<p>no teams</p>") is None
    assert team_logo(None) is None


def test_card_label():
    def card(name, src):
        return f'<span class="wf-hover-card"><a href="/team/1/x"><img src="{src}"><span class="text-of">{name}</span></a></span>'

    html = card("G2 Esports", "//owcdn.net/g2.png") + card("New Team", "/img/vlr/tmp/vlr.png")
    assert card_label(html, "New-look G2 beat New Team") == "G2 Esports"
    assert card_label(html, "New Team sign a coach") == "New Team"  # no logo needed
    # no team in the headline: the event, not whichever team the text happens to link to
    assert card_label(html, "Playoff draw revealed", "VCT 2026: Pacific Stage 2") == "Pacific Stage 2"
    assert card_label(None, "Draw revealed", "Valorant Masters London 2026") == "Masters London 2026"
    assert card_label(None, "Draw revealed") is None


def test_main_photo_preferred_over_first_picture():
    row = {"url": "https://x/a", "source": "vlr", "game": "valorant", "title": "t", "date": None,
           "html": '<p>text</p><img src="https://x/inline.jpg">'}
    assert clean_row(row)["image"] == "https://x/inline.jpg"
    assert clean_row(row, {"https://x/a": "https://x/backfilled.jpg"})["image"] == "https://x/backfilled.jpg"
    assert clean_row({**row, "image": "https://x/main.jpg"}, {"https://x/a": "https://x/b.jpg"})["image"] == "https://x/main.jpg"


def make_row(**overrides):
    """A valid raw row; pass keyword args to change any field."""
    row = {
        "url": "https://www.vlr.gg/123/some-news",
        "source": "vlr",
        "game": "valorant",
        "title": "Paper Rex win Masters",
        "date": "2026-01-01T00:00:00Z",
        "html": "<p>Paper Rex won the final.</p>",
        "text": None,
    }
    row.update(overrides)
    return row


def test_whitespace_only_html():
    assert html_to_text("   \n  ") == ""


def test_html_without_block_tags_falls_back_to_all_text():
    assert html_to_text("just <b>some</b>   text") == "just some text"


def test_drops_tweet_embed():
    html = (
        "<p>The roster is official.</p>"
        '<blockquote class="twitter-tweet"><p>tweet text</p></blockquote>'
    )
    assert html_to_text(html) == "The roster is official."


def test_parse_date_without_timezone_is_utc():
    assert parse_date("2026-05-01T10:00:00") == "2026-05-01T10:00:00Z"


def test_parse_date_date_only():
    assert parse_date("2026-05-01") == "2026-05-01T00:00:00Z"


def test_parse_date_empty_string():
    assert parse_date("") is None


def test_url_key_is_case_insensitive():
    assert url_key("https://VLR.gg/News/1") == url_key("https://vlr.gg/news/1")


def test_url_key_different_paths_differ():
    assert url_key("https://vlr.gg/1") != url_key("https://vlr.gg/2")


def test_clean_row_news_kind_and_html_preferred():
    art = clean_row(make_row(text="fallback text that should be ignored"))
    assert art["kind"] == "news"
    assert art["text"] == "Paper Rex won the final."


def test_clean_row_id_same_for_url_variants():
    a = clean_row(make_row(url="https://www.vlr.gg/123/some-news/"))
    b = clean_row(make_row(url="https://vlr.gg/123/some-news?ref=home"))
    assert a["id"] == b["id"]
    assert len(a["id"]) == 12


def test_clean_row_missing_date_and_title():
    art = clean_row(make_row(date=None, title=None))
    assert art["date"] is None
    assert art["title"] == ""
