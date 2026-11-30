"""News, source, fetch, and statistics endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import get_sources
from app.database import get_db
from app.models import NewsArticle
from app.schemas import ArticlePage, ArticleRead, FetchResponse, SourceRead, StatsResponse
from app.services.news_fetcher import fetch_news

router = APIRouter(prefix="/api", tags=["news"])


@router.get("/news", response_model=ArticlePage)
def list_news(page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100),
              category: str | None = None, source: str | None = None, search: str | None = None,
              db: Session = Depends(get_db)):
    query = select(NewsArticle)
    conditions = []
    if category:
        conditions.append(NewsArticle.category.ilike(f"%{category}%"))
    if source:
        conditions.append(NewsArticle.source.ilike(f"%{source}%"))
    if search:
        term = f"%{search}%"
        conditions.append(or_(NewsArticle.title.ilike(term), NewsArticle.description.ilike(term)))
    if conditions:
        query = query.where(*conditions)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = db.scalars(query.order_by(NewsArticle.published_at.desc().nullslast(), NewsArticle.created_at.desc())
                       .offset((page - 1) * limit).limit(limit)).all()
    return ArticlePage(items=items, page=page, limit=limit, total=total)


@router.get("/news/{article_id}", response_model=ArticleRead)
def get_news(article_id: int, db: Session = Depends(get_db)):
    article = db.get(NewsArticle, article_id)
    if article is None:
        raise HTTPException(status_code=404, detail="Article not found")
    return article


@router.post("/news/fetch", response_model=FetchResponse)
def trigger_fetch(db: Session = Depends(get_db)):
    return fetch_news(db)


@router.get("/sources", response_model=list[SourceRead])
def list_sources():
    return [SourceRead(name=s.name, url=s.url, category=s.category, enabled=s.enabled) for s in get_sources()]


@router.get("/stats", response_model=StatsResponse)
def stats(db: Session = Depends(get_db)):
    total = db.scalar(select(func.count(NewsArticle.id))) or 0
    counts = db.execute(select(NewsArticle.category, func.count(NewsArticle.id)).group_by(NewsArticle.category)).all()
    return StatsResponse(total_articles=total, categories={category: count for category, count in counts})
