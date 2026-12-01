"""Normalize incoming RSS metadata before persistence and comparison."""

import hashlib
import html
import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from bs4 import BeautifulSoup

TRACKING_KEYS = {"fbclid", "gclid", "mc_cid", "mc_eid"}


def clean_text(value: str | None) -> str:
    if not value:
        return ""
    return " ".join(BeautifulSoup(html.unescape(value), "html.parser").get_text(" ").split())


def normalize_title(value: str) -> str:
    value = unicodedata.normalize("NFKC", clean_text(value)).casefold()
    value = re.sub(r"https?://\S+", " ", value)
    value = re.sub(r"[^\w]+", " ", value, flags=re.UNICODE)
    return " ".join(value.split())


def title_digest(value: str) -> str:
    return hashlib.sha256(normalize_title(value).encode("utf-8")).hexdigest()


def canonical_url(value: str) -> str:
    """Remove fragments, default ports, www, and common tracking parameters."""
    try:
        parts = urlsplit(value.strip())
        scheme = parts.scheme.casefold()
        host = (parts.hostname or "").casefold().removeprefix("www.")
        if not host or scheme not in {"http", "https"}:
            return ""
        port = parts.port
        if port and not ((scheme == "https" and port == 443) or (scheme == "http" and port == 80)):
            host = f"{host}:{port}"
        path = re.sub(r"/{2,}", "/", parts.path or "/").rstrip("/") or "/"
        query = [(key, val) for key, val in parse_qsl(parts.query, keep_blank_values=True)
                 if not key.casefold().startswith("utm_") and key.casefold() not in TRACKING_KEYS]
        return urlunsplit((scheme, host, path, urlencode(sorted(query)), ""))
    except (TypeError, ValueError):
        return ""


def content_digest(title: str, description: str = "") -> str:
    normalized = normalize_title(f"{title} {description[:1200]}")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()
