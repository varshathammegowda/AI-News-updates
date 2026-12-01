"""API response schemas."""

from datetime import datetime

import json

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ArticleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    description: str
    url: str
    source: str
    published_at: datetime | None
    collected_at: datetime
    category: str
    image_url: str | None
    author: str | None
    is_processed: bool
    importance_score: float | None
    importance_reason: str = ""
    summary: str = ""
    why_it_matters: str = ""
    impact: str = ""
    entities: list[str] = Field(default_factory=list)
    relevant: bool = True
    duplicate_of_id: int | None = None

    @field_validator("entities", mode="before")
    @classmethod
    def parse_entities(cls, value):
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except (TypeError, ValueError):
                return []
        return value if isinstance(value, list) else []


class ArticlePage(BaseModel):
    items: list[ArticleRead]
    page: int
    limit: int
    total: int


class SourceRead(BaseModel):
    name: str
    url: str
    category: str
    enabled: bool


class SourceFetchResult(BaseModel):
    source: str
    fetched: int
    inserted: int
    duplicates: int
    error: str | None = None


class FetchResponse(BaseModel):
    results: list[SourceFetchResult]
    fetched: int
    inserted: int
    duplicates: int
    failed_sources: int


class StatsResponse(BaseModel):
    total_articles: int
    categories: dict[str, int]
    important_articles: int = 0
    duplicate_stories: int = 0


class HealthResponse(BaseModel):
    status: str = Field(default="ok")
