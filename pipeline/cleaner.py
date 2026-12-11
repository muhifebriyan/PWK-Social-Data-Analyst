from __future__ import annotations

import re
from pathlib import Path
import yaml

BASE_DIR = Path(__file__).resolve().parent.parent
TAXONOMY_PATH = BASE_DIR / "config" / "taxonomy.yaml"

URL_RE = re.compile(r"https?://\S+|www\.\S+")
WHITESPACE_RE = re.compile(r"\s+")


def load_taxonomy() -> dict:
    with TAXONOMY_PATH.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def clean_text(text: str) -> str:
    if not text:
        return ""
    cleaned = URL_RE.sub("", text)
    cleaned = WHITESPACE_RE.sub(" ", cleaned).strip()
    return cleaned


def is_spam(text: str, spam_patterns: list[str] | None = None) -> bool:
    if not text or len(text.strip()) < 8:
        return True
    lower = text.lower()
    patterns = spam_patterns if spam_patterns is not None else load_taxonomy().get("spam_patterns", [])
    return any(p.lower() in lower for p in patterns)


def compute_engagement_score(likes: int, comments: int, shares: int, views: int) -> float:
    """Bobot komposit: komentar & share bernilai lebih tinggi karena memicu diskusi isu."""
    return round(likes * 1.0 + comments * 2.5 + shares * 3.0 + (views * 0.02), 2)
