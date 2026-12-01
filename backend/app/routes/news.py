"""News, source, fetch, and statistics endpoints."""

from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import NEWS_CATEGORIES, get_sources
from app.database import get_db
from app.models import NewsArticle
from app.schemas import ArticlePage, ArticleRead, FetchResponse, SourceRead, StatsResponse
from app.services.news_fetcher import fetch_news

router = APIRouter(prefix="/api", tags=["news"])


@router.get("/news", response_model=ArticlePage)
def list_news(page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100),
              category: str | None = None, source: str | None = None, search: str | None = None,
              from_date: date | None = None, to_date: date | None = None,
              min_importance: float | None = Query(None, ge=1, le=10),
              include_duplicates: bool = True,
              relevant_only: bool = True,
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
    if from_date:
        conditions.append(NewsArticle.published_at >= datetime.combine(from_date, time.min, tzinfo=timezone.utc))
    if to_date:
        conditions.append(NewsArticle.published_at <= datetime.combine(to_date, time.max, tzinfo=timezone.utc))
    if min_importance is not None:
        conditions.append(NewsArticle.importance_score >= min_importance)
    if not include_duplicates:
        conditions.append(NewsArticle.duplicate_of_id.is_(None))
    if relevant_only:
        conditions.append(NewsArticle.relevant.is_(True))
    if conditions:
        query = query.where(*conditions)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = db.scalars(query.order_by(NewsArticle.published_at.desc().nullslast(), NewsArticle.created_at.desc())
                       .offset((page - 1) * limit).limit(limit)).all()
    return ArticlePage(items=items, page=page, limit=limit, total=total)


@router.get("/news/trending", response_model=list[ArticleRead])
def trending_news(limit: int = Query(6, ge=1, le=20), db: Session = Depends(get_db)):
    since = datetime.now(timezone.utc) - timedelta(days=30)
    coverage = (select(NewsArticle.story_key, func.count(NewsArticle.id).label("coverage_count"))
                .where(NewsArticle.created_at >= since).group_by(NewsArticle.story_key).subquery())
    return db.scalars(select(NewsArticle).join(coverage, NewsArticle.story_key == coverage.c.story_key)
                      .where(NewsArticle.relevant.is_(True), NewsArticle.duplicate_of_id.is_(None), NewsArticle.created_at >= since)
                      .order_by(coverage.c.coverage_count.desc(), NewsArticle.importance_score.desc().nullslast(),
                                NewsArticle.published_at.desc().nullslast()).limit(limit)).all()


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
    important = db.scalar(select(func.count(NewsArticle.id)).where(NewsArticle.importance_score >= 7)) or 0
    duplicates = db.scalar(select(func.count(NewsArticle.id)).where(NewsArticle.duplicate_of_id.is_not(None))) or 0
    return StatsResponse(total_articles=total, categories={category: count for category, count in counts},
                         important_articles=important, duplicate_stories=duplicates)


@router.get("/categories")
def list_categories(db: Session = Depends(get_db)):
    counts = dict(db.execute(select(NewsArticle.category, func.count(NewsArticle.id)).group_by(NewsArticle.category)).all())
    names = dict.fromkeys((*NEWS_CATEGORIES, *counts.keys()))
    return [{"name": name, "count": counts.get(name, 0)} for name in names]
