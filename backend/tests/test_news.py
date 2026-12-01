from datetime import datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import NEWS_CATEGORIES, NewsSource, _positive_float, get_sources
from app.database import Base, get_db
from app.main import app
from app.models import NewsArticle
from app.services.deduplicator import content_hash, exact_duplicate
from app.services.news_fetcher import NewsFetcher, _parse_date
from app.services.normalization import canonical_url, normalize_title, title_digest
from app.services.scoring import score_article
from app.services.deduplicator import related_story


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
    assert articles[0].normalized_url == "https://example.com/model"
    assert articles[0].importance_score is not None
    assert articles[0].importance_reason
    assert articles[0].is_processed is True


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


def test_http_failure_from_one_feed_does_not_abort_batch(database, monkeypatch):
    good_source = NewsSource("Good", "https://example.com/good.xml", "AI News")
    bad_source = NewsSource("Offline", "https://example.com/offline.xml", "AI News")

    def get(url, **kwargs):
        if url == bad_source.url:
            raise httpx.ConnectError("feed offline")
        request = httpx.Request("GET", url)
        return httpx.Response(200, content=RSS, request=request)

    monkeypatch.setattr("app.services.news_fetcher.httpx.get", get)
    with database() as session:
        result = NewsFetcher([bad_source, good_source]).fetch_all(session)

    assert result.failed_sources == 1
    assert result.results[0].error == "feed offline"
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
    assert {"Generative AI", "AI Agents", "Research", "AI Security", "AI Policy / Regulation"}.issubset(NEWS_CATEGORIES)


def test_source_configuration_parses_string_false(monkeypatch):
    monkeypatch.setenv("NEWS_SOURCES", '[{"name":"Disabled","url":"https://example.com/feed","category":"AI News","enabled":"false"}]')
    assert get_sources()[0].enabled is False


def test_invalid_timeout_configuration_uses_fallback():
    assert _positive_float("TEST_TIMEOUT", "not-a-number", 5.0) == 5.0
    assert _positive_float("TEST_TIMEOUT", "0", 5.0) == 5.0


def test_not_found_article_returns_404(client):
    response = client.get("/api/news/9999")
    assert response.status_code == 404


def test_url_and_title_normalization():
    assert canonical_url("HTTPS://WWW.Example.com:443/story/?utm_source=feed&x=1#section") == "https://example.com/story?x=1"
    assert normalize_title("  New <b>AI</b> model:  GPT-5! ") == "new ai model gpt 5"
    assert title_digest("Same headline") == title_digest(" SAME   headline ")


def test_similarity_groups_related_headlines(database):
    title = "OpenAI releases GPT-5 with advanced reasoning capabilities"
    with database() as session:
        session.add(NewsArticle(title=title, description="", url="https://example.com/one", source="One",
                                category="AI Models", content_hash=content_hash(title, "https://example.com/one")))
        session.commit()
        related = related_story(session, "OpenAI releases GPT-5 with advanced reasoning features")
    assert related is not None
    assert related.title == title


def test_same_headline_from_another_source_is_preserved_as_related(database):
    title = "OpenAI releases GPT-5 with advanced reasoning capabilities"
    with database() as session:
        session.add(NewsArticle(title=title, description="", url="https://example.com/one", source="One",
                                category="AI Models", content_hash=content_hash(title, "https://example.com/one")))
        session.commit()
        assert exact_duplicate(session, "https://another.example/story", title, "Two") is None
        assert related_story(session, title).source == "One"


def test_malformed_publication_date_is_ignored():
    assert _parse_date({"published_parsed": (2025, 1, 1)}) is None
    assert _parse_date({"published_parsed": (2025, 13, 1, 0, 0, 0)}) is None


def test_importance_score_is_bounded_and_explained():
    from types import SimpleNamespace
    article = SimpleNamespace(title="Major open source AI model release", description="New model benchmark", source="OpenAI News")
    score, reason = score_article(article)
    assert 1 <= score <= 10
    assert "signal" in reason or "relevance" in reason or "source" in reason


def test_api_date_importance_and_pagination_filters(client, database):
    with database() as session:
        for index, (score, published) in enumerate(((9.0, datetime(2025, 11, 10, tzinfo=timezone.utc)), (5.0, datetime(2025, 11, 8, tzinfo=timezone.utc)))):
            title = f"Filtered model {index}"
            session.add(NewsArticle(title=title, description="AI details", url=f"https://example.com/filter-{index}",
                                    source="Example", category="AI Models", importance_score=score, published_at=published,
                                    content_hash=content_hash(title, f"https://example.com/filter-{index}")))
        session.commit()
    response = client.get("/api/news", params={"from_date": "2025-11-09", "min_importance": 8, "page": 1, "limit": 1})
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert len(response.json()["items"]) == 1
    next_page = client.get("/api/news", params={"page": 2, "limit": 1, "relevant_only": "false"})
    assert next_page.status_code == 200
    assert next_page.json()["page"] == 2


def test_trending_route_precedes_numeric_article_detail_route(client, database):
    title = "New AI reasoning model release"
    url = "https://example.com/trending"
    with database() as session:
        session.add(NewsArticle(title=title, description="A meaningful new model", url=url, source="Example",
                                category="AI Models", importance_score=8, content_hash=content_hash(title, url)))
        session.commit()
    response = client.get("/api/news/trending")
    assert response.status_code == 200
    assert response.json()[0]["title"] == title
