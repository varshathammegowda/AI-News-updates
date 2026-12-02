"""RSS/Atom fetching, normalization, and persistence."""

import json
import logging
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

import feedparser
import httpx
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import NewsSource, REQUEST_TIMEOUT_SECONDS, get_sources
from app.models import NewsArticle
from app.schemas import FetchResponse, SourceFetchResult
from app.services.classifier import classify_category, is_ai_relevant
from app.services.deduplicator import content_hash, exact_duplicate, related_story, story_digest
from app.services.enrichment import enrich_article
from app.services.normalization import canonical_url, clean_text, title_digest
from app.services.scoring import score_article

logger = logging.getLogger(__name__)

MAX_AI_ENRICHMENTS = 5


def _valid_url(value: str) -> bool:
    parsed = urlsplit(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


_clean_text = clean_text


def _parse_date(entry) -> datetime | None:
    try:
        parsed = entry.get("published_parsed") or entry.get("updated_parsed")
        if parsed:
            if len(parsed) < 6:
                return None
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
        self.ai_enrichment_count = 0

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
                normalized_url = canonical_url(link)
                if exact_duplicate(db, link, title, source.name):
                    duplicates += 1
                    continue
                digest = content_hash(title, link)
                raw_content = entry.get("content") or []
                content = raw_content[0].get("value", "") if raw_content else ""
                description = _clean_text(content or entry.get("summary") or entry.get("description") or "")
                author = entry.get("author")
                story_match = related_story(db, title, description)
                category = classify_category(title, description, source.category)
                article = NewsArticle(
                    title=title[:500], description=description, url=link,
                    source=source.name, published_at=_parse_date(entry), category=category,
                    image_url=_image(entry), author=_clean_text(author)[:255] or None,
                    content_hash=digest, normalized_url=normalized_url,
                    title_hash=title_digest(title), story_key=story_digest(title, story_match.id if story_match else None),
                    duplicate_of_id=story_match.id if story_match else None,
                    relevant=(is_ai_relevant(title, description) or "ai" in category.casefold() or "ai" in source.name.casefold()),
                    is_processed=True,
                )
                deterministic_score, score_reason = score_article(article)
                article.importance_score = deterministic_score
                article.importance_reason = score_reason
                article.summary = description[:360] or title
                article.why_it_matters = ""
                article.impact = ""
                enriched = None
                if article.relevant and self.ai_enrichment_count < MAX_AI_ENRICHMENTS:
                    self.ai_enrichment_count += 1
                    enriched = enrich_article(title, description, source.name)
                if enriched:
                    article.relevant = enriched.relevant
                    article.category = enriched.category
                    article.summary = enriched.summary
                    article.why_it_matters = enriched.why_it_matters
                    article.impact = enriched.impact
                    article.entities = json.dumps(enriched.entities, ensure_ascii=False)
                    article.importance_score = round(max(1.0, min(10.0, 0.65 * deterministic_score + 0.35 * enriched.importance_score)), 1)
                    article.importance_reason = f"Deterministic: {score_reason}; AI signal: {enriched.importance_score}/10"
                db.add(article)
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
