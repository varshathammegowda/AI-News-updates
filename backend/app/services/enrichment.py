"""Optional OpenAI-compatible structured article enrichment."""

import json
import logging

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL, LLM_TIMEOUT, NEWS_CATEGORIES

logger = logging.getLogger(__name__)


class EnrichmentResult(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    relevant: bool
    category: str = Field(min_length=2, max_length=100)
    summary: str = Field(min_length=10, max_length=700)
    why_it_matters: str = Field(min_length=10, max_length=700)
    impact: str = Field(min_length=3, max_length=500)
    importance_score: int = Field(ge=1, le=10)
    entities: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("category")
    @classmethod
    def supported_category(cls, value: str) -> str:
        if value not in NEWS_CATEGORIES:
            raise ValueError("Unsupported news category")
        return value


def enrich_article(title: str, description: str, source: str) -> EnrichmentResult | None:
    """Return validated enrichment, or None for missing credentials/provider errors."""
    if not LLM_API_KEY:
        return None
    endpoint = LLM_BASE_URL.rstrip("/")
    if not endpoint.endswith("/chat/completions"):
        endpoint += "/chat/completions"
    prompt = {
        "title": title,
        "source": source,
        "article_text": description[:7000],
        "task": "Summarize only facts supported by the provided text. If it is not meaningfully about AI, set relevant false. Return exactly the requested JSON fields.",
    }
    try:
        response = httpx.post(
            endpoint,
            headers={"Authorization": f"Bearer {LLM_API_KEY}"},
            json={"model": LLM_MODEL, "temperature": 0.1, "response_format": {"type": "json_object"},
                  "messages": [{"role": "system", "content": "You are a factual AI news editor. Never infer missing facts."},
                               {"role": "user", "content": json.dumps(prompt)}]},
            timeout=LLM_TIMEOUT,
        )
        response.raise_for_status()
        payload = response.json()
        raw = payload["choices"][0]["message"]["content"]
        return EnrichmentResult.model_validate_json(raw)
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, ValidationError) as exc:
        logger.warning("AI enrichment failed gracefully: %s", exc)
        return None
