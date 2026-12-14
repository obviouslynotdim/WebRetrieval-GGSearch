"""Turn raw crawl output into clean articles.

Reads data/raw/*.jsonl, writes data/processed/articles.jsonl with one
article per line:

    id, url, source, game, kind, title, date, text, words, image, logo, label

    python -m ggsearch.clean
"""
import hashlib
import json
import re
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import lxml.html

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
# article url -> main photo, for rows crawled before the spiders saved it (scripts/backfill_images.py)
IMAGES = RAW_DIR / "images.json"
OUT = ROOT / "data" / "processed" / "articles.jsonl"

MIN_WORDS = 50

BLOCKS = {"p", "h1", "h2", "h3", "h4", "h5", "li", "blockquote", "tr", "pre"}

# things inside the article body that aren't the article
DROP = (
    "//script | //style | //noscript | //iframe | //figcaption"
    # vlr: team/player links carry a hidden hover card with the whole roster
    " | //*[contains(@class, 'wf-hover-card')]"
    # one esports: lists of links to other articles between paragraphs
    " | //*[contains(@class, 'cross-linking')]"
    " | //blockquote[contains(@class, 'twitter-tweet') or contains(@class, 'instagram-media')"
    " or contains(@class, 'tiktok-embed')]"
)

# promo / byline lines, matched at the start of a paragraph
BOILERPLATE = re.compile(
    r"^(read more|also read|related:|follow one esports|by:|photo:|image credit"
    r"|for (dota 2|mlbb|mobile legends|valorant) (match results|news)"
    r"|subscribe to|join our)",
    re.IGNORECASE,
)
# a paragraph that's just a photo caption, e.g. "Sacy with the trophy. (Photo by X/Riot Games)"
CAPTION = re.compile(r"\((photo|image)s? (by|from|credit|courtesy)[^)]*\)\s*$", re.IGNORECASE)

# rough guess at hero guides / build pages, which ONE Esports has a lot of.
# kept in the index but marked, so we can filter or down-weight them later
GUIDE_TITLE = re.compile(
    r"\b(guide|best builds?|counter|counters to|tier list|how to|best heroes|emblems?|combos"
    r"|watch order|redeem codes?|skins?)\b",
    re.IGNORECASE,
)


# a block that is nothing but one link this long is a "related article" headline
LINK_ONLY_WORDS = 6


def norm_space(s):
    return re.sub(r"\s+", " ", s).strip()


def is_link_only(el, text):
    links = el.findall(".//a")
    if len(links) != 1 or len(text.split()) < LINK_ONLY_WORDS:
        return False
    return norm_space(links[0].text_content()) == text


def html_to_text(html):
    """Article html -> plain text, one paragraph per line."""
    if not html or not html.strip():
        return ""
    root = lxml.html.fragment_fromstring(html, create_parent="div")
    for el in root.xpath(DROP):
        el.drop_tree()

    paras = []
    for el in root.iter(*BLOCKS):
        # only take the innermost block, so <li><p>x</p></li> isn't counted twice
        if any(d.tag in BLOCKS for d in el.iterdescendants()):
            continue
        if el.tag == "tr":
            text = " | ".join(norm_space(c.text_content()) for c in el.iter("td", "th"))
        else:
            text = norm_space(el.text_content())
        if text.strip(" |") and not BOILERPLATE.match(text) and not CAPTION.search(text) \
                and not is_link_only(el, text):
            paras.append(text)

    if not paras:
        paras = [norm_space(root.text_content())]
    return "\n".join(paras)


# promo banners link out to these ("join our Telegram"), never article photos
PROMO_LINK = re.compile(r"(t\.me|telegram|discord|twitter\.com|x\.com|facebook|instagram|tiktok|youtube)", re.IGNORECASE)
# the same picture on more than this many articles is a banner or logo, not a photo
MAX_IMAGE_REUSE = 3


def first_image(html):
    """Url of the first real picture in the article (for result cards), or None."""
    if not html or not html.strip():
        return None
    root = lxml.html.fragment_fromstring(html, create_parent="div")
    for el in root.xpath(DROP):
        el.drop_tree()
    for img in root.iter("img"):
        src = (img.get("src") or img.get("data-src") or "").strip()
        if not src or src.startswith("data:") or src.endswith(".svg") or "flag" in src:
            continue
        if "twimg.com/profile_images" in src:  # who wrote an embedded tweet
            continue
        link = next((a for a in img.iterancestors("a")), None)
        if link is not None and PROMO_LINK.search(link.get("href", "")):
            continue
        if src.startswith("//"):
            src = "https:" + src
        if not src.startswith("http"):
            continue
        # gosugamers serves tiny previews with ?w=100; drop it for the full picture
        return re.sub(r"\?w=\d+$", "", src)
    return None


# words headlines leave out of a team's name: "G2 Esports" -> "G2", "Team Liquid" -> "Liquid"
TEAM_WORDS = re.compile(r"^Team | (Esports|eSports|Gaming|Clan|DIVISION)$")
TEAM_SHORT = {"Natus Vincere": "NAVI", "FunPlus Phoenix": "FPX", "Paper Rex": "PRX", "KIWOOM DRX": "DRX",
              "100 Thieves": "100T", "Ninjas in Pyjamas": "NiP", "DetonatioN FocusMe": "DFM"}


def plain(text):
    """Without accents: headlines write both KRÜ and KRU."""
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def title_position(name, title):
    """Where a headline names this team, by full name, short name or initials. None if it doesn't."""
    name, title = plain(name), plain(title)
    initials = "".join(c for c in name if c.isupper()) if " " in name else ""
    names = {name, TEAM_WORDS.sub("", name), TEAM_SHORT.get(name, "")} | ({initials} if len(initials) > 2 else set())
    spots = []
    for n in names - {""}:
        # the shortest names need the same capitals, or the team BIG matches "a big win"
        flags = re.IGNORECASE if len(n) > 3 else 0
        if m := re.search(rf"(?<!\w){re.escape(n)}(?!\w)", title, flags):
            spots.append(m.start())
    return min(spots, default=None)


def linked_teams(html):
    """(name, logo or None) of every team a vlr article links to, from the links' hover cards."""
    if not html or "wf-hover-card" not in html:
        return []
    root = lxml.html.fragment_fromstring(html, create_parent="div")
    teams = []
    for link in root.xpath("//*[contains(@class, 'wf-hover-card')]//a[contains(@href, '/team/')][.//img]"):
        name = norm_space(link.xpath("string(.//*[contains(@class, 'text-of')])"))
        src = link.xpath("string(.//img/@src)").strip()
        if "owcdn.net" not in src:  # teams without a logo get vlr's placeholder
            src = None
        elif src.startswith("//"):
            src = "https:" + src
        teams.append((name, src))
    return teams


def team_logo(html, title=""):
    """Logo of the team a vlr article is about, or None. The team named earliest in the title
    wins. With none in the title, it has to be the only team in the article: one logo on a story
    about the whole league would mislead."""
    logos = []
    for name, src in linked_teams(html):
        if src:
            spot = title_position(name, title)
            logos.append((len(title) if spot is None else spot, src))
    if not logos:
        return None
    spot, src = min(logos, key=lambda x: x[0])
    return src if spot < len(title) or len({s for _, s in logos}) == 1 else None


def card_label(html, title="", event=None):
    """Words for the card of a vlr article when its picture doesn't load: the team named earliest
    in the title, else the event ("VCT 2026: Pacific Stage 2" -> "Pacific Stage 2"), else None."""
    spots = [(spot, name) for name, _ in linked_teams(html) if (spot := title_position(name, title)) is not None]
    if spots:
        return min(spots)[1]
    event = re.sub(r"^Valorant ", "", norm_space(event or ""))
    return re.sub(r"^(VCT|Champions Tour)\b[^:]*: ", "", event) or None


def parse_date(value):
    """Any ISO-ish date from the crawlers -> 'YYYY-MM-DDTHH:MM:SSZ' in UTC, or None."""
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def url_key(url):
    """Same article with a different query string or trailing slash -> same key."""
    parts = urlsplit(url)
    return f"{parts.netloc.removeprefix('www.')}{parts.path.rstrip('/')}".lower()


def clean_row(row, photos=None):
    text = html_to_text(row.get("html"))
    if not text and row.get("text"):
        text = norm_space(row["text"])

    title = norm_space(row.get("title") or "")
    return {
        "id": hashlib.sha1(url_key(row["url"]).encode()).hexdigest()[:12],
        "url": row["url"],
        "source": row["source"],
        "game": row["game"],
        "kind": "guide" if GUIDE_TITLE.search(title) else "news",
        "title": title,
        "date": parse_date(row.get("date")),
        "text": text,
        "words": len(text.split()),
        # the article's main photo if we have it, else the first picture in the text
        "image": row.get("image") or (photos or {}).get(row["url"]) or first_image(row.get("html")),
        # shown when there's no photo
        "logo": team_logo(row.get("html"), title),
        # written on the card when no picture loads
        "label": card_label(row.get("html"), title, row.get("event")),
        # kept until main() has checked for overused pictures, then dropped
        "_inline": first_image(row.get("html")),
    }


def read_raw(raw_dir=RAW_DIR):
    for path in sorted(raw_dir.glob("*.jsonl")):
        with open(path, encoding="utf8") as f:
            for line in f:
                line = line.strip()
                if line:
                    yield json.loads(line)


def main():
    seen = set()
    dropped = Counter()
    kept = []

    photos = json.loads(IMAGES.read_text()) if IMAGES.exists() else {}
    for row in read_raw():
        key = url_key(row["url"])
        if key in seen:
            dropped["duplicate url"] += 1
            continue
        seen.add(key)

        art = clean_row(row, photos)
        if not art["title"]:
            dropped["no title"] += 1
        elif art["words"] < MIN_WORDS:
            dropped[f"under {MIN_WORDS} words"] += 1
        else:
            kept.append(art)

    # a picture on many articles is a banner or event logo: use the article's own first
    # picture instead if that one is unique enough, else a team logo, else keep the shared one
    reuse = Counter(a["image"] for a in kept if a["image"])
    reuse.update(a["_inline"] for a in kept if a["_inline"] and a["_inline"] != a["image"])
    for art in kept:
        inline = art.pop("_inline")
        if art["image"] and reuse[art["image"]] > MAX_IMAGE_REUSE:
            if inline and reuse[inline] <= MAX_IMAGE_REUSE:
                art["image"] = inline
            elif art["logo"]:
                art["image"] = None
        if art["image"]:
            art["logo"] = None

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf8") as f:
        for art in kept:
            f.write(json.dumps(art, ensure_ascii=False) + "\n")

    print(f"wrote {len(kept)} articles to {OUT.relative_to(ROOT)}")
    for reason, n in dropped.most_common():
        print(f"  dropped {n}: {reason}")
    by_source = Counter((a["source"], a["game"]) for a in kept)
    for (source, game), n in sorted(by_source.items()):
        print(f"  {source:<16} {game:<9} {n}")
    print(f"  no photo: {sum(not a['image'] for a in kept)} ({sum(bool(a['logo']) for a in kept)} show a team logo)")
    print(f"  no date: {sum(a['date'] is None for a in kept)}")
    print(f"  marked as guides: {sum(a['kind'] == 'guide' for a in kept)}")


if __name__ == "__main__":
    main()
