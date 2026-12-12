"""Spiders for sites that have the WordPress REST API open.

Instead of crawling article pages we page through /wp-json/wp/v2/posts,
100 posts per request, filtered by the game's categories. Much faster and
lighter on their server than fetching every article page.
"""
import html
from urllib.parse import urlencode

import scrapy
from w3lib.html import remove_tags


class WordPressSpider(scrapy.Spider):
    base_url = None
    # game -> category slugs on that site
    categories = {}
    per_page = 100

    def __init__(self, max_pages=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.max_pages = int(max_pages) if max_pages else None
        self.seen = set()

    def api(self, endpoint, **params):
        return f"{self.base_url}/wp-json/wp/v2/{endpoint}?{urlencode(params)}"

    async def start(self):
        for game, slugs in self.categories.items():
            yield scrapy.Request(
                self.api("categories", slug=",".join(slugs), _fields="id,slug"),
                callback=self.parse_categories,
                cb_kwargs={"game": game},
            )

    def parse_categories(self, response, game):
        ids = [str(c["id"]) for c in response.json()]
        if not ids:
            self.logger.warning("no categories found for %s", game)
            return
        yield self.posts_request(game, ids, page=1)

    def posts_request(self, game, ids, page):
        url = self.api(
            "posts",
            categories=",".join(ids),
            per_page=self.per_page,
            page=page,
            orderby="date",
            order="desc",
            _fields="id,date_gmt,modified_gmt,link,title,content,categories,featured_media,yoast_head_json.og_image",
        )
        return scrapy.Request(url, callback=self.parse_posts, cb_kwargs={"game": game, "ids": ids, "page": page})

    def parse_posts(self, response, game, ids, page):
        items = []
        for post in response.json():
            # a post can be filed under two games, keep the first one we see
            if post["id"] in self.seen:
                continue
            self.seen.add(post["id"])
            items.append({
                "source": self.name,
                "game": game,
                "url": post["link"],
                "title": html.unescape(remove_tags(post["title"]["rendered"])).strip(),
                "date": post["date_gmt"] + "Z",
                "modified": post["modified_gmt"] + "Z",
                "html": post["content"]["rendered"],
                "wp_id": post["id"],
                "wp_categories": post["categories"],
                "image": og_image(post),
                "featured_media": post.get("featured_media") or None,
            })

        # posts without an og:image only give a media id; look those up, 100 per request
        need = [i for i in items if not i["image"] and i["featured_media"]]
        if need:
            yield scrapy.Request(
                self.api("media", include=",".join(str(i["featured_media"]) for i in need), per_page=100,
                         _fields="id,source_url,media_details.sizes.medium_large.source_url"),
                callback=self.parse_media, cb_kwargs={"items": items}, dont_filter=True,
            )
        else:
            yield from items

        total_pages = int(response.headers.get("X-WP-TotalPages", 1))
        if page == 1:
            self.logger.info("%s: %s posts over %s pages", game, response.headers.get("X-WP-Total", b"?").decode(), total_pages)
        if page < total_pages and (self.max_pages is None or page < self.max_pages):
            yield self.posts_request(game, ids, page + 1)


    def parse_media(self, response, items):
        urls = {m["id"]: media_url(m) for m in response.json()}
        for item in items:
            item["image"] = item["image"] or urls.get(item["featured_media"])
            yield item


def og_image(post):
    images = (post.get("yoast_head_json") or {}).get("og_image") or []
    return images[0].get("url") if images else None


def media_url(media):
    """A mid-sized copy if WordPress made one (lighter for cards), else the original."""
    sizes = (media.get("media_details") or {}).get("sizes") or {}
    return (sizes.get("medium_large") or {}).get("source_url") or media.get("source_url")


class OneEsportsSpider(WordPressSpider):
    name = "oneesports"
    allowed_domains = ["oneesports.gg"]
    base_url = "https://www.oneesports.gg"
    categories = {
        "mlbb": ["mobile-legends"],
        "dota2": ["dota2"],
        "valorant": ["valorant"],
    }


class TiebreakerTimesSpider(WordPressSpider):
    name = "tiebreakertimes"
    allowed_domains = ["tiebreakertimes.com.ph"]
    base_url = "https://tiebreakertimes.com.ph"
    categories = {
        "mlbb": ["mobile-legends", "mpl-ph"],
    }
