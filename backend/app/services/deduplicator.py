"""Stable article hashing and duplicate checks."""

import hashlib
import re
import unicodedata
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import NewsArticle


def canonical_url(url: str) -> str:
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower()
    if parts.port and parts.port not in (80, 443):
        host = f"{host}:{parts.port}"
    path = parts.path.rstrip("/")
    return urlunsplit((parts.scheme.lower(), host, path, parts.query, ""))


def content_hash(title: str, url: str) -> str:
    normalized = unicodedata.normalize("NFKC", title).casefold()
    normalized = re.sub(r"\s+", " ", normalized).strip()
    key = f"{canonical_url(url)}\n{normalized}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def article_exists(db: Session, digest: str) -> bool:
    return db.scalar(select(NewsArticle.id).where(NewsArticle.content_hash == digest)) is not None
