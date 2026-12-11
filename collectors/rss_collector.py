from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus
import feedparser

from collectors.base import BaseCollector, UnifiedEvent


class GoogleNewsRSSCollector(BaseCollector):
    """Collector gratis tanpa API key untuk berita lokal Purwakarta via Google News RSS."""

    platform = "google_news"

    def collect(self, target: str = "Purwakarta", limit: int = 20) -> list[UnifiedEvent]:
        query = quote_plus(target)
        url = f"https://news.google.com/rss/search?q={query}&hl=id&gl=ID&ceid=ID:id"
        feed = feedparser.parse(url)
        events: list[UnifiedEvent] = []

        for entry in feed.entries[:limit]:
            published_dt = datetime.now(timezone.utc)
            if getattr(entry, "published", None):
                try:
                    published_dt = parsedate_to_datetime(entry.published)
                except (TypeError, ValueError):
                    pass

            title = getattr(entry, "title", "").strip()
            link = getattr(entry, "link", "").strip()
            ext_id = getattr(entry, "id", link) or title

            events.append(
                UnifiedEvent(
                    platform=self.platform,
                    external_id=ext_id[:120],
                    event_type="news",
                    author=getattr(getattr(entry, "source", None), "title", "google_news"),
                    published_at=published_dt,
                    text_content=title,
                    url=link,
                    raw_payload={"title": title, "link": link, "published": getattr(entry, "published", "")},
                )
            )
        return events
