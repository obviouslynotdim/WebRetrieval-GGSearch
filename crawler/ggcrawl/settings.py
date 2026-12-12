from pathlib import Path

BOT_NAME = "ggcrawl"
SPIDER_MODULES = ["ggcrawl.spiders"]
NEWSPIDER_MODULE = "ggcrawl.spiders"

USER_AGENT = "GGSearchBot/0.1 (university project)"

# be polite: obey robots.txt, one request at a time per site, ~2s apart
ROBOTSTXT_OBEY = True
CONCURRENT_REQUESTS_PER_DOMAIN = 1
DOWNLOAD_DELAY = 2
DOWNLOAD_DELAY_JITTER = 0.5
AUTOTHROTTLE_ENABLED = True
AUTOTHROTTLE_START_DELAY = 2
AUTOTHROTTLE_MAX_DELAY = 30

RETRY_TIMES = 3
DOWNLOAD_TIMEOUT = 60

# cache responses while developing so re-running a spider doesn't hit the site again
HTTPCACHE_ENABLED = True
HTTPCACHE_EXPIRATION_SECS = 7 * 24 * 3600
HTTPCACHE_IGNORE_HTTP_CODES = [403, 429, 500, 502, 503, 504]

# one file per spider. Appends, so an interrupted crawl can be resumed with JOBDIR;
# delete the file first for a fresh crawl. Cleaning drops duplicate urls anyway.
RAW_DIR = Path(__file__).resolve().parents[2] / "data" / "raw"
FEEDS = {
    str(RAW_DIR / "%(name)s.jsonl"): {"format": "jsonlines", "encoding": "utf8", "mode": "append"},
}

LOG_LEVEL = "INFO"
REQUEST_FINGERPRINTER_IMPLEMENTATION = "2.7"
TWISTED_REACTOR = "twisted.internet.asyncioreactor.AsyncioSelectorReactor"
