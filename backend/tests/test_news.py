from datetime import datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import NEWS_CATEGORIES, NewsSource, get_sources
from app.database import Base, get_db
from app.main import app
from app.models import NewsArticle
from app.services.deduplicator import content_hash
from app.services.news_fetcher import NewsFetcher


RSS = b"""<?xml version='1.0'?>
<rss version='2.0'><channel><title>Example AI</title>
<item><title>New AI model launched</title><link>https://example.com/model</link>
<description><![CDATA[<p>A new model is available.</p>]]></description>
<pubDate>Mon, 10 Nov 2025 12:00:00 +0530</pubDate><author>Research Desk</author>
<enclosure url='https://example.com/model.jpg' type='image/jpeg'/></item>
</channel></rss>"""


@pytest.fixture
def database():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(engine)

    def override_db():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    try:
        yield session_factory
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture
def client(database):
    with TestClient(app) as test_client:
        yield test_client


def test_health_endpoint(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_article_creation_and_retrieval(client, database):
    url = "https://example.com/created"
    digest = content_hash("Created article", url)
    with database() as session:
        session.add(NewsArticle(
            title="Created article", description="Article description", url=url,
            source="Example", category="AI News", content_hash=digest,
        ))
        session.commit()
    listed = client.get("/api/news", params={"search": "Created article"})
    assert listed.status_code == 200
    article_id = listed.json()["items"][0]["id"]
    retrieved = client.get(f"/api/news/{article_id}")
    assert retrieved.status_code == 200
    assert retrieved.json()["url"] == url


def test_news_filtering(client, database):
    with database() as session:
        for title, url, source, category in (
            ("Research model", "https://example.com/research", "Lab", "AI Research"),
            ("Company launch", "https://example.com/company", "Vendor", "AI Companies"),
        ):
            session.add(NewsArticle(
                title=title, description="AI update", url=url, source=source,
                category=category, content_hash=content_hash(title, url),
            ))
        session.commit()
    response = client.get("/api/news", params={"category": "Research", "source": "Lab", "search": "model"})
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["title"] == "Research model"


def test_fetch_stores_normalized_article_and_skips_duplicate(database, monkeypatch):
    source = NewsSource("Example Feed", "https://example.com/feed.xml", "AI Models")
    request = httpx.Request("GET", source.url)
    monkeypatch.setattr(
        "app.services.news_fetcher.httpx.get",
        lambda *args, **kwargs: httpx.Response(200, content=RSS, request=request),
    )
    fetcher = NewsFetcher([source])
    with database() as session:
        first = fetcher.fetch_all(session)
        second = fetcher.fetch_all(session)
        articles = session.scalars(select(NewsArticle)).all()

    assert first.inserted == 1
    assert first.failed_sources == 0
    assert second.inserted == 0
    assert second.duplicates == 1
    assert len(articles) == 1
    assert articles[0].description == "A new model is available."
    assert articles[0].author == "Research Desk"
    assert articles[0].image_url == "https://example.com/model.jpg"
    assert articles[0].published_at == datetime(2025, 11, 10, 6, 30, tzinfo=timezone.utc)


def test_invalid_feed_is_reported_without_crashing_batch(database, monkeypatch):
    good_source = NewsSource("Good", "https://example.com/good.xml", "AI News")
    bad_source = NewsSource("Bad", "https://example.com/bad.xml", "AI News")
    def get(url, **kwargs):
        request = httpx.Request("GET", url)
        content = RSS if url == good_source.url else b"not an rss or atom document"
        return httpx.Response(200, content=content, request=request)
    monkeypatch.setattr("app.services.news_fetcher.httpx.get", get)

    with database() as session:
        result = NewsFetcher([bad_source, good_source]).fetch_all(session)

    assert result.failed_sources == 1
    assert result.results[0].source == "Bad"
    assert result.results[1].inserted == 1


def test_fetch_api_endpoint_uses_news_fetcher(client, monkeypatch):
    source = NewsSource("Example Feed", "https://example.com/feed.xml", "AI Models")
    request = httpx.Request("GET", source.url)
    monkeypatch.setattr("app.services.news_fetcher.httpx.get", lambda *args, **kwargs: httpx.Response(200, content=RSS, request=request))
    monkeypatch.setattr("app.routes.news.fetch_news", lambda session: NewsFetcher([source]).fetch_all(session))

    response = client.post("/api/news/fetch")

    assert response.status_code == 200
    assert response.json()["inserted"] == 1


def test_all_initial_categories_are_available():
    assert NEWS_CATEGORIES == (
        "AI News", "AI Companies", "AI Research", "AI Models", "AI Agents",
        "AI Hardware", "AI Startups", "AI Regulation",
    )


def test_source_configuration_parses_string_false(monkeypatch):
    monkeypatch.setenv("NEWS_SOURCES", '[{"name":"Disabled","url":"https://example.com/feed","category":"AI News","enabled":"false"}]')
    assert get_sources()[0].enabled is False


def test_not_found_article_returns_404(client):
    response = client.get("/api/news/9999")
    assert response.status_code == 404
