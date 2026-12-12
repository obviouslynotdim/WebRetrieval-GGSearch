"""Find the main photo for articles crawled before the spiders saved it.

New crawls store `image` in each row. For older rows this fills
data/raw/images.json (article url -> photo url), which ggsearch.clean reads:

  wordpress sites   ask the posts API for just the photo fields of posts we
                    already have, 100 per request (no article text again)
  vlr, gosugamers   read the photo from the pages in the crawler's http cache,
                    so no requests to those sites at all

    python scripts/backfill_images.py                      # all four
    python scripts/backfill_images.py vlr gosugamers       # just these
"""
import gzip
import json
import pickle
import sys
import time
from pathlib import Path

import brotli
import requests
import zstandard
from parsel import Selector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "crawler"))

from ggcrawl.spiders.gosugamers import ld_image  # noqa: E402
from ggcrawl.spiders.vlr import header_image  # noqa: E402
from ggcrawl.spiders.wordpress import media_url, og_image  # noqa: E402

RAW = ROOT / "data" / "raw"
OUT = RAW / "images.json"
CACHE = ROOT / "crawler" / ".scrapy" / "httpcache"
WORDPRESS = {"oneesports": "https://www.oneesports.gg", "tiebreakertimes": "https://tiebreakertimes.com.ph"}
USER_AGENT = "GGSearchBot/0.1 (university project)"
DELAY = 5
RETRIES = 5


def raw_rows(source):
    with open(RAW / f"{source}.jsonl", encoding="utf8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def wordpress(source, save):
    base = WORDPRESS[source]
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    def get(endpoint, **params):
        for attempt in range(RETRIES):
            time.sleep(DELAY)
            r = session.get(f"{base}/wp-json/wp/v2/{endpoint}", params={**params, "per_page": 100}, timeout=60)
            if r.status_code != 429:
                r.raise_for_status()
                return json.loads(r.content.decode("utf-8-sig"))
            # asked to slow down: wait as long as they say (or a minute, longer each time)
            wait = int(r.headers.get("Retry-After", 0) or 60 * (attempt + 1))
            print(f"  {source}: too many requests, waiting {wait}s")
            time.sleep(wait)
        r.raise_for_status()

    links = {r["wp_id"]: r["url"] for r in raw_rows(source)}
    done = set(json.loads(OUT.read_text())) if OUT.exists() else set()
    # skip posts we already found a photo for, so a rerun picks up where it stopped
    ids = sorted(i for i, url in links.items() if url not in done)
    found = {}
    for i in range(0, len(ids), 100):
        posts = get("posts", include=",".join(map(str, ids[i:i + 100])),
                    _fields="id,featured_media,yoast_head_json.og_image")
        media = {p["id"]: p.get("featured_media") for p in posts if not og_image(p) and p.get("featured_media")}
        for p in posts:
            if og_image(p):
                found[links[p["id"]]] = og_image(p)
        if media:
            for m in get("media", include=",".join(map(str, media.values())),
                         _fields="id,source_url,media_details.sizes.medium_large.source_url"):
                for post_id, media_id in media.items():
                    if media_id == m["id"]:
                        found[links[post_id]] = media_url(m)
        print(f"  {source}: {min(i + 100, len(ids))}/{len(ids)} posts, {len(found)} photos")
        save(found)
    return found


def cached_pages(spider):
    """(url, html) for every page the crawler cached for this spider."""
    for meta in (CACHE / spider).glob("*/*/pickled_meta"):
        info = pickle.loads(meta.read_bytes())
        body = (meta.parent / "response_body").read_bytes()
        headers = (meta.parent / "response_headers").read_bytes().decode("latin1").lower()
        if "content-encoding: br" in headers:
            body = brotli.decompress(body)
        elif "content-encoding: zstd" in headers:
            body = zstandard.ZstdDecompressor().decompressobj().decompress(body)
        elif body[:2] == b"\x1f\x8b":
            body = gzip.decompress(body)
        yield info["url"], body.decode("utf8", "replace")


def from_cache(source):
    wanted = {r["url"] for r in raw_rows(source)}
    found = {}
    for url, html in cached_pages(source):
        if url not in wanted:
            continue
        sel = Selector(text=html)
        if source == "vlr":
            image = header_image(sel)
        else:
            image = None
            for raw in sel.css('script[type="application/ld+json"]::text').getall():
                try:
                    data = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(data, dict) and data.get("@type") in ("NewsArticle", "Article"):
                    image = ld_image(data)
                    break
        if image:
            found[url] = image
    print(f"  {source}: {len(found)} photos for {len(wanted)} articles (from cache)")
    return found


def main():
    sources = sys.argv[1:] or ["oneesports", "tiebreakertimes", "vlr", "gosugamers"]
    images = json.loads(OUT.read_text()) if OUT.exists() else {}
    def save(found):
        images.update(found)
        OUT.write_text(json.dumps(images))

    for source in sources:
        save(wordpress(source, save) if source in WORDPRESS else from_cache(source))
    print(f"{len(images)} photos in {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
