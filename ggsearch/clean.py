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
# Photos recovered for articles crawled before spiders stored image URLs.
IMAGES = RAW_DIR / "images.json"
OUT = ROOT / "data" / "processed" / "articles.jsonl"

MIN_WORDS = 50

BLOCKS = {"p", "h1", "h2", "h3", "h4", "h5", "li", "blockquote", "tr", "pre"}

# Elements that add noise instead of article content.
DROP = (
    "//script | //style | //noscript | //iframe | //figcaption"
    # vlr: team/player links carry a hidden hover card with the whole roster
    " | //*[contains(@class, 'wf-hover-card')]"
    # one esports: lists of links to other articles between paragraphs
    " | //*[contains(@class, 'cross-linking')]"
    " | //blockquote[contains(@class, 'twitter-tweet') or contains(@class, 'instagram-media')"
    " or contains(@class, 'tiktok-embed')]"
)

# Promotional, byline, and related-content paragraphs to remove.
BOILERPLATE = re.compile(
    r"^(read more|also read|related:|follow one esports|by:|photo:|image credit"
    r"|for (dota 2|mlbb|mobile legends|valorant) (match results|news)"
    r"|subscribe to|join our)",
    re.IGNORECASE,
)
# Photo captions are not part of the article text.
CAPTION = re.compile(r"\((photo|image)s? (by|from|credit|courtesy)[^)]*\)\s*$", re.IGNORECASE)

# Guide and build pages stay in the index but are marked so the app can filter them.
GUIDE_TITLE = re.compile(
    r"\b(guide|best builds?|counter|counters to|tier list|how to|best heroes|emblems?|combos"
    r"|watch order|redeem codes?|skins?)\b",
    re.IGNORECASE,
)


# Long blocks containing only one link are usually related-article headlines.
LINK_ONLY_WORDS = 6


def norm_space(s):
    return re.sub(r"\s+", " ", s).strip()


def is_link_only(el, text):
    links = el.findall(".//a")
    if len(links) != 1 or len(text.split()) < LINK_ONLY_WORDS:
        return False
    return norm_space(links[0].text_content()) == text


def html_to_text(html):
    """Convert article HTML to plain text, keeping one paragraph per line."""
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


# Promotional banners often link to these sites, not to article photos.
PROMO_LINK = re.compile(r"(t\.me|telegram|discord|twitter\.com|x\.com|facebook|instagram|tiktok|youtube)", re.IGNORECASE)
# A widely reused image is probably a banner or logo, not an article photo.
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


# Words that can be removed when matching a team name in a headline.
TEAM_WORDS = re.compile(r"^Team | (Esports|eSports|Gaming|Clan|DIVISION)$")
TEAM_SHORT = {"Natus Vincere": "NAVI", "FunPlus Phoenix": "FPX", "Paper Rex": "PRX", "KIWOOM DRX": "DRX",
              "100 Thieves": "100T", "Ninjas in Pyjamas": "NiP", "DetonatioN FocusMe": "DFM"}


def plain(text):
    """Without accents: headlines write both KRÜ and KRU."""
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def title_position(name, title):
    """Return where a team name first appears in a title, or ``None``."""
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
    """Find the most relevant team logo for a VLR article, if available."""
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
    """Return a team or event name to show when an article image is unavailable."""
    spots = [(spot, name) for name, _ in linked_teams(html) if (spot := title_position(name, title)) is not None]
    if spots:
        return min(spots)[1]
    event = re.sub(r"^Valorant ", "", norm_space(event or ""))
    return re.sub(r"^(VCT|Champions Tour)\b[^:]*: ", "", event) or None


def parse_date(value):
    """Normalize a crawler date to UTC, or return ``None`` if it is invalid."""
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
    """Create a stable key so URL variants count as the same article."""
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
        # Prefer the crawler's main photo, then a recovered photo, then the first inline image.
        "image": row.get("image") or (photos or {}).get(row["url"]) or first_image(row.get("html")),
        # Used as a fallback when no photo is available.
        "logo": team_logo(row.get("html"), title),
        # Displayed on the card if the image cannot be loaded.
        "label": card_label(row.get("html"), title, row.get("event")),
        # Temporary value used to detect overused images.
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

    # Replace images reused across many articles with a more specific image when possible.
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
