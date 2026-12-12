"""Check which of our sources we can actually crawl.

For each site: does robots.txt allow it, does the page load for a plain
crawler (or do we hit a Cloudflare challenge), and if it's WordPress,
how many posts it has per game and when it last published.

    python scripts/check_sources.py
"""
import json
import time
from urllib.robotparser import RobotFileParser

import requests

USER_AGENT = "GGSearchBot/0.1 (university project)"
DELAY = 2

# base url, a page we want to crawl (for liquipedia, their API), and
# WordPress category slugs per game if the site has the API open
SOURCES = {
    "oneesports": ("https://www.oneesports.gg", "/mobile-legends/mobile-legends-beginners-guide/",
                   {"mlbb": ["mobile-legends"], "dota2": ["dota2"], "valorant": ["valorant"]}),
    "tiebreakertimes": ("https://tiebreakertimes.com.ph",
                        "/tbt/sibol-mlbb-bow-out-of-asiad-medal-contention-after-shock-loss-to-indonesia/385291",
                        {"mlbb": ["mobile-legends", "mpl-ph"]}),
    "gosugamers": ("https://www.gosugamers.net", "/mobile-legends/articles", {}),
    "vlr": ("https://www.vlr.gg", "/news", {}),
    "liquipedia": ("https://liquipedia.net", "/dota2/api.php?action=query&meta=siteinfo&format=json", {}),
    # both behind cloudflare as of Dec 2026, kept here so we notice if that changes
    "dotesports": ("https://dotesports.com", "/dota-2/news/", {}),
    "esportsgg": ("https://esports.gg", "/news/mobile-legends/", {}),
}

session = requests.Session()
session.headers["User-Agent"] = USER_AGENT


def get(url, **kw):
    time.sleep(DELAY)
    return session.get(url, timeout=30, **kw)


def as_json(r):
    # some WordPress sites send a BOM before the JSON
    return json.loads(r.content.decode("utf-8-sig"))


def robots_allows(base, path):
    r = get(base + "/robots.txt")
    if r.status_code != 200:
        return None
    rp = RobotFileParser()
    rp.parse(r.text.splitlines())
    return rp.can_fetch(USER_AGENT, base + path)


def page_status(url):
    r = get(url)
    if r.status_code == 403 and "Just a moment" in r.text:
        return "blocked (cloudflare)"
    return str(r.status_code)


def wp_category_ids(base, slugs):
    ids = []
    for slug in slugs:
        r = get(f"{base}/wp-json/wp/v2/categories", params={"slug": slug})
        if r.status_code == 200 and as_json(r):
            ids.append(str(as_json(r)[0]["id"]))
    return ids


def wp_posts(base, category_ids=None):
    """(total posts, date of latest post), or None if the API isn't open."""
    params = {"per_page": 1, "_fields": "date"}
    if category_ids:
        params["categories"] = ",".join(category_ids)
    r = get(f"{base}/wp-json/wp/v2/posts", params=params)
    if r.status_code != 200:
        return None
    try:
        posts = as_json(r)
    except ValueError:  # 200 but not json, e.g. a normal page
        return None
    latest = posts[0]["date"][:10] if posts else "-"
    return int(r.headers.get("X-WP-Total", 0)), latest


def main():
    for name, (base, path, categories) in SOURCES.items():
        print(f"\n{name}  {base}")
        print(f"  robots.txt allows {path}: {robots_allows(base, path)}")
        print(f"  page loads: {page_status(base + path)}")

        result = wp_posts(base)
        if result is None:
            continue
        print(f"  wordpress api: {result[0]} posts, latest {result[1]}")
        for game, slugs in categories.items():
            total, latest = wp_posts(base, wp_category_ids(base, slugs)) or (None, None)
            print(f"    {game}: {total} posts, latest {latest}")


if __name__ == "__main__":
    main()
