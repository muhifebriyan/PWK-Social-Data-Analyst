from __future__ import annotations

import hashlib
import json
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any, Optional
from pydantic import BaseModel, Field


def hash_author(raw_author: str | None) -> str:
    if not raw_author:
        return "anon"
    return hashlib.sha256(raw_author.strip().lower().encode("utf-8")).hexdigest()[:16]


class UnifiedEvent(BaseModel):
    """Format standar semua platform sebelum masuk ke Bronze table (raw_events)."""

    platform: str
    external_id: str
    event_type: str = "post"  # post | comment | news
    parent_external_id: Optional[str] = None
    author: Optional[str] = None
    published_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    text_content: str
    url: Optional[str] = None
    likes_count: int = 0
    comments_count: int = 0
    shares_count: int = 0
    views_count: int = 0
    raw_payload: dict[str, Any] = Field(default_factory=dict)

    @property
    def record_id(self) -> str:
        return f"{self.platform}:{self.external_id}"

    @property
    def author_hash(self) -> str:
        return hash_author(self.author)

    def to_raw_row(self) -> tuple:
        return (
            self.record_id,
            self.platform,
            self.external_id,
            self.event_type,
            self.parent_external_id,
            self.author_hash,
            self.published_at.replace(tzinfo=None),
            self.text_content,
            self.url,
            self.likes_count,
            self.comments_count,
            self.shares_count,
            self.views_count,
            json.dumps(self.raw_payload, ensure_ascii=False, default=str),
        )


class BaseCollector(ABC):
    platform: str

    @abstractmethod
    def collect(self, target: str, limit: int = 20) -> list[UnifiedEvent]:
        """Ambil data dari sumber dan kembalikan sebagai list UnifiedEvent."""
        raise NotImplementedError
