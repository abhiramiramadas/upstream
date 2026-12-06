from . import arxiv, github, hackernews, huggingface, rss

COLLECTORS = {
    "hackernews": hackernews.collect,
    "rss": rss.collect,
    "arxiv": arxiv.collect,
    "github": github.collect,
    "huggingface": huggingface.collect,
}
