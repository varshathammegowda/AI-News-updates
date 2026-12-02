"""Environment-backed application settings and feed source definitions."""

import json
import logging
import math
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

NEWS_CATEGORIES = (
    "AI Models", "Generative AI", "LLMs", "AI Agents", "Research", "Computer Vision",
    "Robotics", "AI Startups", "Big Tech", "AI Tools", "Open Source AI", "AI Security",
    "AI Policy / Regulation", "AI Hardware", "Industry / Business", "AI News", "AI Companies", "AI Research",
)


@dataclass(frozen=True)
class NewsSource:
    name: str
    url: str
    category: str
    enabled: bool = True


DEFAULT_SOURCES = [
    NewsSource("OpenAI News", "https://openai.com/news/rss.xml", "AI Companies"),
    NewsSource("Google AI Blog", "https://blog.research.google/feeds/posts/default", "AI Research"),
    NewsSource("MIT News - Artificial Intelligence", "https://news.mit.edu/topic/mitartificial-intelligence2-rss.xml", "AI Research"),
]


def get_sources() -> list[NewsSource]:
    """Load source definitions from JSON, falling back to built-in public feeds."""
    raw = os.getenv("NEWS_SOURCES", "").strip()
    if not raw:
        return DEFAULT_SOURCES.copy()
    try:
        data = json.loads(raw)
        if not isinstance(data, list):
            raise ValueError("NEWS_SOURCES must be a JSON array")
        sources = []
        for item in data:
            if not isinstance(item, dict):
                raise ValueError("Each source must be a JSON object")
            enabled_value = item.get("enabled", True)
            if isinstance(enabled_value, str):
                enabled = enabled_value.strip().casefold() in {"1", "true", "yes", "on"}
            else:
                enabled = bool(enabled_value)
            sources.append(NewsSource(
                name=str(item["name"]).strip(), url=str(item["url"]).strip(),
                category=str(item["category"]).strip(), enabled=enabled,
            ))
        return sources
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        logger.warning("Invalid NEWS_SOURCES configuration; using defaults: %s", exc)
        return DEFAULT_SOURCES.copy()


def _positive_float(name: str, raw: str, default: float) -> float:
    try:
        value = float(raw)
        if not math.isfinite(value) or value <= 0:
            raise ValueError("value must be finite and greater than zero")
        return value
    except (TypeError, ValueError):
        logger.warning("Invalid %s setting; using %s seconds", name, default)
        return default


DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./ai_news.db")
NEWS_FETCH_TIMEOUT = _positive_float("NEWS_FETCH_TIMEOUT", os.getenv("NEWS_FETCH_TIMEOUT", os.getenv("REQUEST_TIMEOUT_SECONDS", "15")), 15.0)
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

# Kept as an alias for callers that used the original setting name.
REQUEST_TIMEOUT_SECONDS = NEWS_FETCH_TIMEOUT
LLM_API_KEY = os.getenv("LLM_API_KEY", os.getenv("OPENAI_API_KEY", "")).strip()
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://openrouter.ai/api/v1").strip()
LLM_MODEL = os.getenv("LLM_MODEL", "baidu/ernie-5.5-flash-preview:free").strip()
LLM_TIMEOUT = _positive_float("LLM_TIMEOUT", os.getenv("LLM_TIMEOUT", "20"), 20.0)
NEWS_REFRESH_INTERVAL_MINUTES = _positive_float(
    "NEWS_REFRESH_INTERVAL_MINUTES", os.getenv("NEWS_REFRESH_INTERVAL_MINUTES", "60"), 60.0,
)
