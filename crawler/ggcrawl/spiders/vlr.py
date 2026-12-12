import scrapy


class VlrSpider(scrapy.Spider):
    """Valorant news from VLR.gg.

    Walks /news?page=N (about 25 articles per page, newest first) and
    follows each article.
    """

    name = "vlr"
    allowed_domains = ["vlr.gg"]

    def __init__(self, max_pages=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.max_pages = int(max_pages) if max_pages else None

    async def start(self):
        yield scrapy.Request("https://www.vlr.gg/news?page=1", cb_kwargs={"page": 1})

    def parse(self, response, page):
        links = response.css("a.wf-module-item::attr(href)").getall()
        for href in links:
            yield response.follow(href, callback=self.parse_article)

        if links and (self.max_pages is None or page < self.max_pages):
            yield scrapy.Request(f"https://www.vlr.gg/news?page={page + 1}", cb_kwargs={"page": page + 1})

    def parse_article(self, response):
        body = response.css(".article-body").get()
        if not body:
            return
        yield {
            "source": self.name,
            "game": "valorant",
            "url": response.url,
            "title": " ".join(response.css(".wf-title.mod-article-title ::text").getall()).strip(),
            "date": response.css(".article-meta time::attr(datetime)").get(),
            "event": " ".join(response.css(".article-header-event ::text").getall()).strip() or None,
            "image": header_image(response),
            "html": body,
        }


def header_image(response):
    """The article's preview photo, unless it's vlr's generic logo card."""
    url = response.css('meta[property="og:image"]::attr(content)').get()
    if not url or "/img/vlr/" in url:
        return None
    return "https:" + url if url.startswith("//") else url
