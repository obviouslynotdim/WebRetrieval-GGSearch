from ggsearch.dedup import dedup

FILLER = (
    "The tournament continues next week with the remaining teams fighting for a spot "
    "in the playoffs while fans wait to see who will lift the trophy at the end of the season. "
)


def art(id, source, date, title, text, game="mlbb"):
    return {"id": id, "source": source, "game": game, "date": date, "title": title,
            "text": text, "words": len(text.split())}


def test_near_identical_text_grouped_even_months_apart():
    text = "Win Diamonds in the ONE Esports Fantasy Challenge. " + FILLER * 3
    arts = [
        art("a", "oneesports", "2021-01-01T00:00:00Z", "Fantasy Challenge is back", text),
        art("b", "oneesports", "2021-06-01T00:00:00Z", "Fantasy Challenge is back again", text + " Good luck."),
    ]
    dedup(arts)
    assert arts[0]["dup_id"] == arts[1]["dup_id"] == "a"
    assert arts[0]["cluster_id"] == arts[1]["cluster_id"]


def test_reworded_story_on_two_sites_grouped():
    arts = [
        art("a", "oneesports", "2022-10-12T10:00:00Z", "OhMyV33nus crowned MPL PH Season 10 MVP",
            "Blacklist International roamer OhMyV33nus won the MPL PH Season 10 regular season MVP award."),
        art("b", "tiebreakertimes", "2022-10-13T08:00:00Z", "OhMyV33nus named MPL PH 10 MVP",
            "OhMyV33nus of Blacklist International bagged the regular season MVP award of MPL PH Season 10."),
    ]
    dedup(arts)
    assert arts[0]["cluster_id"] == arts[1]["cluster_id"] == "a"
    assert arts[0]["dup_id"] != arts[1]["dup_id"]  # different wording, so not near-duplicates
    assert arts[0]["is_rep"] and not arts[1]["is_rep"]


def test_same_words_too_far_apart_not_grouped():
    arts = [
        art("a", "oneesports", "2022-10-12T10:00:00Z", "OhMyV33nus crowned MPL PH MVP",
            "Blacklist International roamer OhMyV33nus won the MPL PH regular season MVP award."),
        art("b", "tiebreakertimes", "2023-04-01T08:00:00Z", "OhMyV33nus named MPL PH MVP",
            "OhMyV33nus of Blacklist International bagged the MPL PH regular season MVP award."),
    ]
    dedup(arts)
    assert arts[0]["cluster_id"] != arts[1]["cluster_id"]


def test_same_site_follow_ups_not_grouped():
    arts = [
        art("a", "oneesports", "2021-04-02T00:00:00Z", "Singapore Major Playoffs Day 3 schedule",
            "Day 3 of the Singapore Major playoffs features Team Secret against PSG.LGD."),
        art("b", "oneesports", "2021-04-03T00:00:00Z", "Singapore Major Playoffs Day 4 schedule",
            "Day 4 of the Singapore Major playoffs features Team Secret against Invictus Gaming."),
    ]
    dedup(arts)
    assert arts[0]["cluster_id"] != arts[1]["cluster_id"]


def test_similar_story_in_different_games_not_grouped():
    arts = [
        art("a", "oneesports", "2024-05-01T00:00:00Z", "Team Liquid win the grand final",
            "Team Liquid won the grand final in front of a packed arena.", game="dota2"),
        art("b", "vlr", "2024-05-01T00:00:00Z", "Team Liquid take the grand final",
            "Team Liquid took the grand final in front of a sold out arena.", game="valorant"),
    ]
    dedup(arts)
    assert arts[0]["cluster_id"] != arts[1]["cluster_id"]


def test_unrelated_articles_stay_alone():
    arts = [
        art("a", "oneesports", "2024-05-01T00:00:00Z", "RRQ sign a new jungler", "RRQ announced a new jungler for MPL ID."),
        art("b", "tiebreakertimes", "2024-05-01T00:00:00Z", "Falcons sweep TNC", "Team Falcons swept TNC in MPL PH week 3."),
    ]
    dedup(arts)
    assert arts[0]["cluster_id"] == "a" and arts[1]["cluster_id"] == "b"
    assert arts[0]["is_rep"] and arts[1]["is_rep"]
