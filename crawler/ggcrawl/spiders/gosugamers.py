import json
import re

from scrapy.spiders import SitemapSpider

GAMES = {"dota2": "dota2", "mobile-legends": "mlbb", "valorant": "valorant"}


class GosuGamersSpider(SitemapSpider):
    """Dota 2, MLBB and Valorant articles from GosuGamers.

    Their sitemap index has one sitemap per quarter
    (sitemap.xml?type=articles&year=2025&quarter=3). We only follow those,
    from `since` onwards, and only keep article urls for our three games.

        scrapy crawl gosugamers -a since=2022
    """

    name = "gosugamers"
    allowed_domains = ["gosugamers.net"]
    sitemap_urls = ["https://www.gosugamers.net/sitemap.xml"]
    sitemap_follow = [r"type=articles"]
    sitemap_rules = [(r"gosugamers\.net/(%s)/" % "|".join(GAMES), "parse_article")]

    def __init__(self, since=2020, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.since = int(since)

    def sitemap_filter(self, entries):
        for entry in entries:
            year = re.search(r"year=(\d{4})", entry["loc"])
            if year and int(year.group(1)) < self.since:
                continue
            yield entry

    def parse_article(self, response):
        ld = self.news_article_ld(response)
        if ld is None:
            return

        game = response.url.split("/")[3]
        html = response.css('[class*="content_page-content"]').get()
        yield {
            "source": self.name,
            "game": GAMES[game],
            "url": response.url,
            "title": ld.get("headline", "").strip(),
            "date": ld.get("datePublished"),
            "modified": ld.get("dateModified"),
            "html": html,
            "image": ld_image(ld),
            # fallback for the cleaner if the html block is missing; paragraphs are glued together
            "text": ld.get("articleBody"),
        }

    def news_article_ld(self, response):
        for raw in response.css('script[type="application/ld+json"]::text').getall():
            try:
                data = json.loads(raw)
            except ValueError:
                continue
            if isinstance(data, dict) and data.get("@type") in ("NewsArticle", "Article"):
                return data
        return None


def ld_image(ld):
    """The image in a NewsArticle's structured data: a url, {"url": ...} or a list of either."""
    image = ld.get("image")
    if isinstance(image, list):
        image = image[0] if image else None
    if isinstance(image, dict):
        image = image.get("url")
    return image or None
