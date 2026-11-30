"""API response schemas."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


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


class HealthResponse(BaseModel):
    status: str = Field(default="ok")
