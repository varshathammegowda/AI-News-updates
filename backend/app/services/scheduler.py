"""Small dependency-free periodic feed refresh loop."""

import asyncio
import logging

from app.database import SessionLocal
from app.services.news_fetcher import fetch_news

logger = logging.getLogger(__name__)


def refresh_once() -> None:
    with SessionLocal() as session:
        result = fetch_news(session)
    logger.info("Scheduled feed refresh complete: inserted=%s failed_sources=%s", result.inserted, result.failed_sources)


async def scheduled_refresh(interval_minutes: float) -> None:
    """Refresh feeds on an interval; individual feed failures are already isolated."""
    while True:
        await asyncio.sleep(interval_minutes * 60)
        try:
            await asyncio.to_thread(refresh_once)
        except Exception:
            logger.exception("Scheduled news refresh failed")
