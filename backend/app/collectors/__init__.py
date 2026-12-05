from . import arxiv, github, hackernews, rss

COLLECTORS = {
    "hackernews": hackernews.collect,
    "rss": rss.collect,
    "arxiv": arxiv.collect,
    "github": github.collect,
}
