# GGSearch

A search engine for esports news in Southeast Asia (MLBB, Dota 2, Valorant).

Team 4 project for Information Web Retrieval Analytics, Cambodia Academy of Digital Technology.

**Live site: https://ggsearch.vercel.app**

## Contents

| Section | What's inside |
|---|---|
| [Architecture](#architecture) | Diagram, what each step does, project layout |
| [How to run](#how-to-run) | Install, get the data, start the site, fix common problems |
| [Crawling](#crawling) | Spiders, resuming long crawls, article photos |
| [Cleaning](#cleaning) and [grouping stories](#grouping-duplicate-stories) | From raw pages to clean, grouped articles |
| [Index and search](#index-and-search) | Inverted index, BM25 and the [ranking tweaks](#ranking-tweaks) |
| [Web app](#web-app) | Pages, JSON API and [deploying](#deploying) |
| [Evaluation](#evaluation) | Test questions and metrics |
| [Team](#team) | Who did what |
| [Data sources](#data-sources) | Sites we crawl and why |

## Architecture

```mermaid
flowchart TD
    sites["4 news sites<br/>ONE Esports, Tiebreaker Times,<br/>GosuGamers, VLR.gg"]
    crawl["1. Crawl<br/>crawler/ (Scrapy)"]
    raw[("data/raw/*.jsonl")]
    clean["2. Clean<br/>ggsearch/clean.py"]
    dedup["3. Group stories<br/>ggsearch/dedup.py (MinHash)"]
    articles[("data/processed/<br/>articles.jsonl")]
    index["4. Index<br/>ggsearch/index.py"]
    aliases["Team nicknames<br/>ggsearch/aliases.tsv"]
    pkl[("data/index/bm25.pkl")]
    search["5. Rank<br/>ggsearch/search.py (BM25 + tweaks)"]
    app["6. Web app<br/>app/ (Flask)"]
    user(["Browser or JSON API"])
    evaluation["7. Evaluate<br/>eval/"]

    sites --> crawl --> raw --> clean --> articles
    articles <--> dedup
    articles --> index --> pkl --> search
    aliases --> index
    search --> app
    articles -- "text for snippets" --> app
    app <--> user
    search --> evaluation
```

Steps 1 to 4 run by hand, once per crawl. The web app only reads the two files they produce
(`articles.jsonl` and `bm25.pkl`) and keeps them in memory, so there's no database to set up.

1. **Crawl** with Scrapy: WordPress APIs, news pages and sitemaps (robots.txt respected, ~2s between requests)
2. **Extract and clean** title, date, game and article text
3. **Group duplicate stories** with MinHash, plus key-word overlap for stories reworded by another site
4. **Index** with our own inverted index and a team nickname list
5. **Rank** with BM25, plus nicknames, title boost, freshness boost and game hint
6. **Web app** in Flask with game and date filters
7. **Evaluate** on 40 test questions using P@10, nDCG@10 and MRR

See [the project proposal](docs/Team_4_-_Web_Retrieval_Project_Proposal.docx) for details.

### Layout

```
ggsearch/    core code: cleaning, dedup, index, ranking (imported by app and notebooks)
crawler/     Scrapy project
app/         Flask web app
eval/        test questions, metric scripts
notebooks/   exploration and result charts
scripts/     one-off helpers
tests/       pytest tests
data/        crawled and processed data (not in git)
docs/        proposal and results
```

[Back to contents](#contents)

## How to run

You need Python 3.11 or newer.

### 1. Install

```bash
git clone https://github.com/obviouslynotdim/WebRetrieval-GGSearch.git
cd WebRetrieval-GGSearch
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Get the data

The articles aren't in git, so a fresh clone can't search anything yet. Pick one:

**Copy it from a teammate (fastest).** Ask for these two files and put them here:

```
data/processed/articles.jsonl
data/index/bm25.pkl
```

**Or build it yourself.** This small run gets about 300 articles from one site, enough to try it:

```bash
cd crawler
scrapy crawl oneesports -a max_pages=1
cd ..
python -m ggsearch.clean && python -m ggsearch.dedup && python -m ggsearch.index
```

For the full data, run every spider first (see [Crawling](#crawling)). It takes a long time,
since we wait about 2 seconds between requests.

### 3. Start the site

```bash
python -m app
```

Open http://127.0.0.1:5000 and search for something like "RRQ roster change". Stop it with Ctrl+C.

### 4. Run the tests (optional)

```bash
python -m pytest
```

### If something goes wrong

| Problem | Fix |
|---|---|
| The page says "No index yet" | `data/index/bm25.pkl` is missing: do step 2, then restart the app |
| `No module named flask` (or similar) | Turn the environment on: `source .venv/bin/activate` |
| Port 5000 is taken, or macOS shows an AirPlay error | Use another port: `PORT=5050 python -m app` |
| New data or nicknames don't show up | Rebuild with `python -m ggsearch.index`, then restart the app |

Working on the notebooks? Run `nbstripout --install` once. It strips their outputs on commit,
which saves us merge conflicts.

[Back to contents](#contents)

## Crawling

```bash
cd crawler
scrapy list                       # available spiders
scrapy crawl oneesports           # writes data/raw/oneesports.jsonl
scrapy crawl oneesports -a max_pages=1   # quick test run

# long crawls: JOBDIR lets you stop (Ctrl+C once) and resume with the same command
scrapy crawl vlr -s JOBDIR=.scrapy/jobs/vlr
scrapy crawl gosugamers -a since=2020 -s JOBDIR=.scrapy/jobs/gosugamers
```

Each row also gets the article's main photo (`image`): the WordPress featured image, VLR's
preview image, or GosuGamers' structured-data image. For rows crawled before that was added,
`python scripts/backfill_images.py` fills `data/raw/images.json` (WordPress through a light API
call, VLR and GosuGamers from the crawler's local cache, so no new requests to those sites).
VLR articles without a photo show the logo of the team they're about (`logo`). If VLR's
pictures don't load, which is the case on the live site, the card shows the team or event name instead (`label`). Anything else
without a picture gets a tile in its game's colours.

Output is appended to `data/raw/<spider>.jsonl`. Delete that file (and the JOBDIR) if you
want a fresh crawl. Don't pass `-o` as well, it adds a second writer to the same file.

Responses are cached in `crawler/.scrapy/` for a week, so re-running a spider while
working on it won't hit the site again.

## Cleaning

```bash
python -m ggsearch.clean
```

Reads everything in `data/raw/`, pulls the article text out of the html (drops captions,
embeds, "READ MORE" lines and VLR's hover cards), normalises dates to UTC, removes repeated
urls and articles under 50 words, and writes `data/processed/articles.jsonl`.

Each article also gets `kind`: `guide` or `news`, a rough guess from the title. ONE Esports
has a lot of hero guides and skin posts that aren't really esports news.

## Grouping duplicate stories

```bash
python -m ggsearch.dedup    # run after ggsearch.clean
```

Adds three fields to every article in `data/processed/articles.jsonl`:

- `dup_id`: near-identical text, found with MinHash on word 5-shingles (similarity >= 0.5)
- `cluster_id`: same story, including reworded versions from other sites: same game,
  published within 2 days, sharing at least 25% of key words in the title and opening
- `is_rep`: true for the earliest article in its story; results can show that one and fold the rest

Finding so far: copied text barely exists in our sources (MinHash finds 20 articles, all
same-site templates), and only 2.4% of articles share a story with another one. MinHash alone
would miss every cross-site story. See `notebooks/02_duplicates_analysis.ipynb`.

## Index and search

```bash
python -m ggsearch.index                       # builds data/index/bm25.pkl (a few seconds)
python -m ggsearch.search "rrq roster change"
python -m ggsearch.search "grand final" --game dota2 --since 2024-01-01 --no-guides
```

Our own inverted index (`ggsearch/index.py`) with two fields, `title` and `all`
(title + text), stored as numpy arrays. `ggsearch/search.py` ranks with Okapi BM25
(k1 = 1.2, b = 0.75) on `all`, can filter by game, date and guide posts, and by default
shows one article per story (`cluster_id`).

The tokenizer (`ggsearch/text.py`) lowercases, strips accents and drops a short stopword
list. No stemming, since it breaks team and player names.

### Ranking tweaks

On top of BM25, each one can be switched on or off (`Config` in `ggsearch/search.py`):

| Tweak | What it does |
|---|---|
| nicknames | `ggsearch/aliases.tsv` maps names to one token in articles and queries, so "RRQ" = "Rex Regum Qeon", "TI" = "The International". Team-editable; rebuild the index after changing it |
| title boost | adds 0.5 x BM25 on the headline |
| freshness | only when the query sounds recent ("latest", "last night", "this week"...): score x (1 + 2 x 0.5^(age / 365 days)), and those words aren't searched for. "Now" is the newest article we have |
| game hint | a query clearly about one game ("dota", "MPL", "VCT", "TI12", "M5") halves the score of other games |

Named combinations used in the evaluation (`--run`): `bm25`, `alias`, `title`, `fresh`,
`fresh_always`, `game`, `full` (the default).

```bash
python -m ggsearch.search "latest dota 2 roster changes" --run bm25
python -m ggsearch.search "latest dota 2 roster changes" --run full
```

The nickname list is hand-made. Liquipedia's terms don't allow pulling it from their site
automatically (see Data sources).

Full pipeline after a crawl:

```bash
python -m ggsearch.clean && python -m ggsearch.dedup && python -m ggsearch.index
```

## Web app

```bash
python -m app                 # http://127.0.0.1:5000  (use 127.0.0.1: on macOS, localhost:5000 is AirPlay)
DEBUG=1 python -m app         # same thing, auto-reloads on code changes (local use only)
```

| Page | What's there |
|---|---|
| `/` | Big search box, latest news highlights that scroll by themselves, news cards from each game, stories several sites covered, a row per game, and cards showing what GGSearch does that plain BM25 doesn't |
| `/search?q=...` | Results with highlighted snippets and pictures, filters (game, dates, hide guides), a switch to compare with plain BM25, and notes on what the ranker did with the query |
| `/game/mlbb`, `/game/dota2`, `/game/valorant` | Newest news for one game as cards, with a search box limited to that game |
| `/story/<id>` | Every site's article about one story, earliest first |
| `/about` | How it works: pipeline, ranking tweaks, data, team |
| `/api/search?q=...` | Search results as JSON |

Card pictures are each article's main photo (falling back to the first picture in the text),
loaded from the source site. Articles without one, or whose picture the site has since deleted,
get a card in the game's colour. The app loads the index once at startup, so
restart it after rebuilding the index.

### Deploying

We host it on Vercel's free plan. The data isn't in git, so deploy from a computer that has it:

```bash
python scripts/build_vercel.py     # collects the app and compressed data in build/vercel/ (~30 MB)
cd build/vercel
npx vercel login                   # first time only
npx vercel deploy --prod
```

Run both the build and the deploy again after changing the site or rebuilding the index. Pushing to
GitHub doesn't update the live site.

On any other server, run it with gunicorn, never with `DEBUG=1`:

```bash
gunicorn "app:create_app()" --preload --workers 2 --bind 0.0.0.0:${PORT:-8000}
```

That server also needs `data/processed/articles.jsonl` and `data/index/bm25.pkl` (or their `.gz`
copies). `data/raw/` and `crawler/.scrapy/` aren't needed.

## Evaluation

Results are in [docs/results.md](docs/results.md). They use grades made by an AI (Claude), not by the team.

40 test questions and the scripts to judge and score them are in `eval/`. Grades
go in `eval/judgments.csv`. See [eval/README.md](eval/README.md) for the steps and judging rules.

## Team

| Member | Main job |
|---|---|
| Sao Sethavathanak | Crawling, project coordination |
| Hong Layeang | Cleaning and duplicate grouping |
| Soun Sokhunmony | Index and nickname list |
| Kong Visal | Ranking and search page |
| Eang Haysan | Evaluation and write-up |

## Data sources

| Source | Games | How we get it |
|---|---|---|
| ONE Esports | MLBB, Dota 2, Valorant | WordPress API (~6,600 posts, stopped publishing mid-2025) |
| Tiebreaker Times | MLBB (MPL PH) | WordPress API (~2,300 posts, still active) |
| GosuGamers | Dota 2, MLBB | article pages from their sitemap |
| VLR.gg | Valorant | news pages |

Changes from the proposal:

- Dot Esports and Esports.gg block crawlers (Cloudflare), so we replaced them with Tiebreaker
  Times and GosuGamers.
- We no longer limit articles to 2024 onwards. ONE Esports stopped publishing in July 2025, so
  2024+ alone wasn't enough.
- No Liquipedia. Its API terms say api.php is for editing and "use of the API for non-editing
  purposes is not supported", and automated access to its normal pages "is not permitted".
  Data use needs an approved key for their LiquipediaDB API. Without that, the nickname list
  (`ggsearch/aliases.tsv`) is hand-made instead of taken from Liquipedia.

Run `python scripts/check_sources.py` to re-check access.

Crawled data is not committed to this repo.
