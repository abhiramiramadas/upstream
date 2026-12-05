"""Newly created GitHub repositories that are already gathering stars.

GitHub has no official "trending" API, so this uses repository search:
repos created inside the window, sorted by stars. Set GITHUB_TOKEN for a
higher rate limit (unauthenticated search allows 10 requests a minute).
"""
from datetime import datetime, timedelta, timezone
import re
import httpx
from .base import RawItem, parse_iso
from .. import config

API = "https://api.github.com/search/repositories"
MIN_STARS = 20
PAGES_PER_WEEK = 2

# Search results are flooded with malware-bait repos ("<paid app> for Windows 10/11")
# carrying a few hundred bought stars. Bot stars almost never come with forks, and the
# descriptions follow a template, so either signal is enough to drop a repo.
SPAM_TEXT = re.compile(
    r"for windows 1[01]|windows 10/11|crack(ed)?\b|keygen|activator|license key|full version|free download"
    r"|\bmod menu\b|\bcheats?\b|\bgta ?vi\b|grand theft auto",
    re.IGNORECASE,
)
FORKLESS_STAR_LIMIT = 100

# Repo topics that only name a programming language say what a repo is written in,
# not what it is about, so they are not used for topic matching.
LANGUAGE_TAGS = {
    "typescript", "javascript", "python", "python3", "rust", "rust-lang", "go", "golang", "java", "kotlin",
    "swift", "c", "cpp", "c-plus-plus", "csharp", "dotnet", "ruby", "php", "dart", "scala", "zig", "lua",
    "html", "css", "shell", "bash",
}


def is_spam(repo: dict) -> bool:
    text = f"{repo.get('full_name', '')} {repo.get('description') or ''}"
    if SPAM_TEXT.search(text):
        return True
    stars, forks = int(repo.get("stargazers_count") or 0), repo.get("forks_count")
    return forks == 0 and stars >= FORKLESS_STAR_LIMIT


def collect(client: httpx.Client, since: datetime, until: datetime | None = None) -> list[RawItem]:
    """Top-starred new repos, sampled equally from each week of the window.

    A single stars-sorted search would favour older repos (they've had longer to
    gather stars) and make recent weeks look quieter than they are.
    """
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token := config.github_token():
        headers["Authorization"] = f"Bearer {token}"
    until = until or datetime.now(timezone.utc).replace(tzinfo=None)
    items: list[RawItem] = []
    end = until.date()
    while end >= since.date():
        start = max(since.date(), end - timedelta(days=6))
        for page in range(1, PAGES_PER_WEEK + 1):
            response = client.get(API, headers=headers, params={
                "q": f"created:{start.isoformat()}..{end.isoformat()} stars:>={MIN_STARS}",
                "sort": "stars", "order": "desc", "per_page": 100, "page": page,
            })
            response.raise_for_status()
            repos = response.json().get("items", [])
            items.extend(i for i in (parse_repo(r) for r in repos) if i)
            if len(repos) < 100:
                break
        end = start - timedelta(days=1)
    return items


def parse_repo(repo: dict) -> RawItem | None:
    created = parse_iso(repo.get("created_at"))
    if not repo.get("full_name") or not created or repo.get("fork") or is_spam(repo):
        return None
    return RawItem(
        external_id=f"github:{repo['id']}",
        title=repo["full_name"] + (f" — {repo['description']}" if repo.get("description") else ""),
        url=repo["html_url"],
        source="GitHub",
        published_at=created,
        summary=repo.get("description") or "",
        author=(repo.get("owner") or {}).get("login", ""),
        engagement=int(repo.get("stargazers_count") or 0),
        # repo topics are the author's own labels; the language field is not (a TypeScript
        # repo isn't news about JavaScript runtimes), so it is left out of matching
        extra_text=" ".join(t for t in (repo.get("topics") or []) if t.lower() not in LANGUAGE_TAGS),
    )
