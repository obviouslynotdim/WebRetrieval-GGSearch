# GGSearch

A search engine for esports news in Southeast Asia (MLBB, Dota 2, Valorant).

Team 4 project for Information Web Retrieval Analytics, Cambodia Academy of Digital Technology.

## Pipeline

1. **Crawl** with Scrapy from site sitemaps (robots.txt respected, 2s delay); Liquipedia through its API
2. **Extract and clean** title, date, game and article text
3. **Group duplicate stories** with MinHash
4. **Index** with our own inverted index and a team nickname list
5. **Rank** with BM25, plus title boost, freshness boost and nickname expansion
6. **Search page** in Flask with game and date filters
7. **Evaluate** on 40 test questions using P@10, nDCG@10 and MRR

See [the project proposal](docs/Team_4_-_Web_Retrieval_Project_Proposal.docx) for details.

## Setup

Python 3.11+.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
nbstripout --install   # strips notebook outputs on commit, saves us merge conflicts
```

## Layout

```
ggsearch/    core code: cleaning, dedup, index, ranking (imported by app and notebooks)
crawler/     Scrapy project
app/         Flask search page
eval/        test questions, relevance judgments, metric scripts
notebooks/   exploration and result charts
scripts/     one-off helpers
data/        crawled and processed data (not in git)
docs/        proposal and report
```

## Team

| Member | Main job |
|---|---|
| Sao Sethavathanak | Crawling, project coordination |
| Hong Layeang | Cleaning and duplicate grouping |
| Soun Sokhunmony | Index and nickname list |
| Kong Visal | Ranking and search page |
| Eang Haysan | Evaluation and write-up |

## Data sources

ONE Esports, Dot Esports, Esports.gg, VLR.gg and [Liquipedia](https://liquipedia.net) (CC-BY-SA). Crawled data is not committed to this repo.
