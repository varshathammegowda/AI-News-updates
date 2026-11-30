"""RSS/Atom fetching, normalization, and persistence."""

import logging
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

import feedparser
import httpx
from bs4 import BeautifulSoup
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import NewsSource, REQUEST_TIMEOUT_SECONDS, get_sources
from app.models import NewsArticle
from app.schemas import FetchResponse, SourceFetchResult
from app.services.deduplicator import article_exists, content_hash

logger = logging.getLogger(__name__)


def _valid_url(value: str) -> bool:
    parsed = urlsplit(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _clean_text(value: str | None) -> str:
    if not value:
        return ""
    return " ".join(BeautifulSoup(value, "html.parser").get_text(" ").split())


def _parse_date(entry) -> datetime | None:
    try:
        parsed = entry.get("published_parsed") or entry.get("updated_parsed")
        if parsed:
            return datetime(*parsed[:6], tzinfo=timezone.utc)
        raw = entry.get("published") or entry.get("updated")
        if raw:
            value = parsedate_to_datetime(raw)
            return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    except (TypeError, ValueError, OverflowError, IndexError):
        logger.debug("Ignoring malformed publication date", exc_info=True)
    return None


def _image(entry) -> str | None:
    candidates = []
    for link in entry.get("links", []):
        if link.get("type", "").startswith("image/"):
            candidates.append(link.get("href"))
    for key in ("media_thumbnail", "media_content"):
        for media in entry.get(key, []) or []:
            candidates.append(media.get("url"))
    for candidate in candidates:
        if candidate and _valid_url(candidate):
            return candidate
    return None


class NewsFetcher:
    def __init__(self, sources: list[NewsSource] | None = None, timeout: float = REQUEST_TIMEOUT_SECONDS):
        self.sources = sources if sources is not None else get_sources()
        self.timeout = timeout

    def fetch_all(self, db: Session) -> FetchResponse:
        results = []
        for source in self.sources:
            if not source.enabled:
                continue
            try:
                results.append(self.fetch_source(db, source))
            except Exception as exc:  # isolate provider/parser/database errors per source
                db.rollback()
                logger.exception("Feed ingestion failed for %s", source.name)
                results.append(SourceFetchResult(source=source.name, fetched=0, inserted=0, duplicates=0, error=str(exc)))
        return FetchResponse(
            results=results,
            fetched=sum(item.fetched for item in results),
            inserted=sum(item.inserted for item in results),
            duplicates=sum(item.duplicates for item in results),
            failed_sources=sum(item.error is not None for item in results),
        )

    def fetch_source(self, db: Session, source: NewsSource) -> SourceFetchResult:
        if not _valid_url(source.url):
            raise ValueError("Source URL must be an absolute HTTP or HTTPS URL")
        response = httpx.get(source.url, timeout=self.timeout, headers={"User-Agent": "AI-News-Intelligence/0.1"}, follow_redirects=True)
        response.raise_for_status()
        parsed = feedparser.parse(response.content)
        if not parsed.entries and getattr(parsed, "bozo", False):
            raise ValueError("Invalid RSS/Atom feed")
        inserted = duplicates = 0
        for entry in parsed.entries:
            try:
                title = _clean_text(entry.get("title"))
                link = (entry.get("link") or "").strip()
                if not title or not _valid_url(link):
                    continue
                digest = content_hash(title, link)
                if article_exists(db, digest):
                    duplicates += 1
                    continue
                summary = entry.get("summary") or entry.get("description") or ""
                author = entry.get("author")
                db.add(NewsArticle(
                    title=title[:500], description=_clean_text(summary), url=link,
                    source=source.name, published_at=_parse_date(entry), category=source.category,
                    image_url=_image(entry), author=_clean_text(author)[:255] or None,
                    content_hash=digest,
                ))
                db.commit()
                inserted += 1
            except IntegrityError:
                db.rollback()
                duplicates += 1
            except Exception:
                db.rollback()
                logger.exception("Skipping malformed entry from %s", source.name)
        return SourceFetchResult(source=source.name, fetched=len(parsed.entries), inserted=inserted, duplicates=duplicates)


def fetch_news(db: Session) -> FetchResponse:
    return NewsFetcher().fetch_all(db)
