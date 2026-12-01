"""SQLAlchemy database setup."""

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import DATABASE_URL


class Base(DeclarativeBase):
    pass


connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def initialize_database() -> None:
    """Create tables and add enrichment columns to existing SQLite installs."""
    Base.metadata.create_all(bind=engine)
    if not DATABASE_URL.startswith("sqlite"):
        return
    existing = {column["name"] for column in inspect(engine).get_columns("news_articles")}
    additions = {
        "importance_reason": "TEXT NOT NULL DEFAULT ''",
        "summary": "TEXT NOT NULL DEFAULT ''",
        "why_it_matters": "TEXT NOT NULL DEFAULT ''",
        "impact": "TEXT NOT NULL DEFAULT ''",
        "entities": "TEXT NOT NULL DEFAULT '[]'",
        "relevant": "BOOLEAN NOT NULL DEFAULT 1",
        "normalized_url": "VARCHAR(2048) NOT NULL DEFAULT ''",
        "title_hash": "VARCHAR(64) NOT NULL DEFAULT ''",
        "story_key": "VARCHAR(64) NOT NULL DEFAULT ''",
        "duplicate_of_id": "INTEGER",
    }
    with engine.begin() as connection:
        for name, definition in additions.items():
            if name not in existing:
                connection.execute(text(f"ALTER TABLE news_articles ADD COLUMN {name} {definition}"))
    # Backfill comparison keys on records created by the original schema.
    from app.models import NewsArticle
    from app.services.deduplicator import story_digest
    from app.services.normalization import canonical_url, title_digest
    from app.services.classifier import classify_category, is_ai_relevant
    from app.services.scoring import score_article

    with SessionLocal() as session:
        for article in session.query(NewsArticle).all():
            article.normalized_url = article.normalized_url or canonical_url(article.url)
            article.title_hash = article.title_hash or title_digest(article.title)
            article.story_key = article.story_key or story_digest(article.title)
            article.summary = article.summary or article.description[:360] or article.title
            article.is_processed = True
            if article.why_it_matters == "AI development identified from the headline and source description.":
                article.why_it_matters = ""
            if article.impact == "Impact not specified in the feed description.":
                article.impact = ""
            if article.importance_score is None:
                article.category = classify_category(article.title, article.description, article.category)
                article.relevant = (is_ai_relevant(article.title, article.description)
                                    or "ai" in article.category.casefold() or "ai" in article.source.casefold())
                article.importance_score, article.importance_reason = score_article(article)
        session.commit()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
