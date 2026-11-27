# Collectors

Add one module per source in this folder (for example `hackernews.py`, `github.py`, `arxiv.py`).

Recommended collector contract:
- Fetch public source data with explicit timeouts and sensible rate limits.
- Normalise each result into a common source-item shape.
- Preserve the original URL and publication timestamp.
- Deduplicate by canonical URL or source identifier.
- Record collection time and errors; never silently discard failures.

The initial milestone intentionally uses sample data. Live collection is the next implementation phase.
