"""Exact duplicate and conservative related-story matching."""

import hashlib
from difflib import SequenceMatcher

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import NewsArticle
from app.services.normalization import canonical_url, normalize_title, title_digest


def content_hash(title: str, url: str) -> str:
    """Stable key retained for compatibility with existing records and callers."""
    return hashlib.sha256(f"{canonical_url(url)}\n{normalize_title(title)}".encode("utf-8")).hexdigest()


def article_exists(db: Session, digest: str) -> bool:
    return db.scalar(select(NewsArticle.id).where(NewsArticle.content_hash == digest)) is not None


def exact_duplicate(db: Session, url: str, title: str, source: str | None = None) -> NewsArticle | None:
    normalized = canonical_url(url)
    digest = title_digest(title)
    clauses = [NewsArticle.content_hash == content_hash(title, url)]
    if normalized:
        clauses.append(NewsArticle.normalized_url == normalized)
    if source:
        clauses.append((NewsArticle.title_hash == digest) & (NewsArticle.source == source))
    return db.scalars(select(NewsArticle).where(or_(*clauses)).order_by(NewsArticle.id)).first()


def related_story(db: Session, title: str, description: str = "", *, limit: int = 300) -> NewsArticle | None:
    """Find a likely same-event headline; deliberately requires strong similarity."""
    target = normalize_title(title)
    if len(target) < 18:
        return None
    candidates = db.scalars(select(NewsArticle).order_by(NewsArticle.created_at.desc()).limit(limit)).all()
    target_tokens = set(target.split())
    best = None
    best_ratio = 0.0
    for candidate in candidates:
        candidate_title = normalize_title(candidate.title)
        if candidate_title == target:
            return candidate
        tokens = set(candidate_title.split())
        overlap = len(target_tokens & tokens) / max(1, len(target_tokens | tokens))
        ratio = max(SequenceMatcher(None, target, candidate_title).ratio(), overlap)
        if ratio >= 0.86 and ratio > best_ratio:
            best = db.get(NewsArticle, candidate.duplicate_of_id) if candidate.duplicate_of_id else candidate
            best_ratio = ratio
    return best


def story_digest(title: str, related_id: int | None = None) -> str:
    seed = f"related:{related_id}" if related_id is not None else normalize_title(title)
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()
