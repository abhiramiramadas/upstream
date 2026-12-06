"""Hugging Face: Daily Papers (community-upvoted research) and trending new models.

Both are free JSON endpoints with no key. Papers are linked to their arXiv page,
so a paper the arXiv collector already has merges with it (gaining its upvotes as
engagement) instead of counting twice. Models are limited to ones created inside
the window, the same idea as the GitHub collector: new things gaining traction,
not the all-time favourites. Parsing is defensive because these endpoints are
not formally versioned.
"""
from datetime import datetime, timedelta, timezone
import re
import httpx
from .base import RawItem, parse_iso

PAPERS_API = "https://huggingface.co/api/daily_papers"
MODELS_API = "https://huggingface.co/api/models"
MODEL_FIELDS = ("likes", "downloads", "trendingScore", "pipeline_tag", "tags", "createdAt")
# Hub tags that describe packaging or hosting, not what a model is about
NOISE_TAGS = re.compile(r"^(license:|region:|base_model:|dataset:|arxiv:|doi:|deploy:|endpoints_compatible|"
                        r"autotrain_compatible|text-generation-inference|safetensors|transformers|pytorch|"
                        r"has_space|custom_code|model-index|tensorboard|onnx|jax|tf$|en$)")


def collect(client: httpx.Client, since: datetime, until: datetime | None = None) -> list[RawItem]:
    until = until or datetime.now(timezone.utc).replace(tzinfo=None)
    items = collect_papers(client, since, until)
    items += collect_models(client, since)
    return items


def collect_papers(client: httpx.Client, since: datetime, until: datetime) -> list[RawItem]:
    items: list[RawItem] = []
    day = until.date()
    while day >= since.date():
        response = client.get(PAPERS_API, params={"date": day.isoformat(), "limit": 100})
        if response.status_code == 404:          # no papers listed for that day
            day -= timedelta(days=1)
            continue
        response.raise_for_status()
        for entry in response.json() or []:
            item = parse_paper(entry, day)
            if item:
                items.append(item)
        day -= timedelta(days=1)
    return items


def parse_paper(entry: dict, listed_on) -> RawItem | None:
    paper = entry.get("paper") if isinstance(entry.get("paper"), dict) else entry
    arxiv_id = str(paper.get("id") or "").strip()
    title = paper.get("title") or entry.get("title")
    if not re.fullmatch(r"\d{4}\.\d{4,5}", arxiv_id) or not title:
        return None
    published = parse_iso(entry.get("publishedAt")) or parse_iso(paper.get("publishedAt")) \
        or datetime.combine(listed_on, datetime.min.time())
    keywords = paper.get("ai_keywords") or []
    return RawItem(
        external_id=f"arxiv:{arxiv_id}",            # same id as the arXiv collector: merges, never doubles
        title=title,
        url=f"https://arxiv.org/abs/{arxiv_id}",
        source="Hugging Face",
        published_at=published,
        summary=paper.get("summary") or "",
        author=", ".join(a.get("name", "") for a in (paper.get("authors") or [])[:3] if isinstance(a, dict)),
        engagement=int(paper.get("upvotes") or 0) + int(entry.get("numComments") or 0),
        extra_text=" ".join(k for k in keywords if isinstance(k, str)),
    )


def collect_models(client: httpx.Client, since: datetime) -> list[RawItem]:
    params = [("sort", "trendingScore"), ("direction", "-1"), ("limit", "100")]
    params += [("expand[]", f) for f in MODEL_FIELDS]
    response = client.get(MODELS_API, params=params)
    response.raise_for_status()
    return [i for i in (parse_model(m) for m in response.json() or []) if i and i.published_at >= since]


def parse_model(model: dict) -> RawItem | None:
    model_id = model.get("id") or model.get("modelId")
    created = parse_iso(model.get("createdAt"))
    if not model_id or not created:
        return None
    tags = [t for t in (model.get("tags") or []) if isinstance(t, str) and not NOISE_TAGS.match(t)]
    task = (model.get("pipeline_tag") or "").replace("-", " ")
    name = model_id.split("/")[-1].replace("-", " ").replace("_", " ")
    return RawItem(
        external_id=f"hf-model:{model_id}",
        title=f"{model_id} — {task}" if task else model_id,
        url=f"https://huggingface.co/{model_id}",
        source="Hugging Face",
        published_at=created,
        summary=f"New model on Hugging Face: {name}" + (f", for {task}" if task else "") + ".",
        author=model_id.split("/")[0] if "/" in model_id else "",
        engagement=int(model.get("likes") or 0),
        extra_text=" ".join(tags),
    )
