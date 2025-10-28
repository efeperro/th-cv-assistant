"""Shared utility helpers for the TH CV Assistant."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Iterable, List, Optional, Sequence, Tuple, TypeVar

from dateutil import parser as date_parser

T = TypeVar("T")


DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y-%m",
    "%Y/%m/%d",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%b %Y",
    "%B %Y",
    "%Y",
)


def clean_string(value: Optional[str | int | float]) -> Optional[str]:
    """Return a trimmed string with collapsed whitespace or None."""
    if value is None:
        return None
    if not isinstance(value, str):
        value = str(value)
    value = re.sub(r"\s+", " ", value).strip()
    return value or None


def normalize_multiline(text: Optional[str | int | float | List[str]]) -> Optional[str]:
    """Normalize multiline blocks by stripping surrounding whitespace."""
    if not text:
        return None
    if isinstance(text, (int, float)):
        text = str(text)
    if isinstance(text, list):
        text = "\n".join(str(item) for item in text)
    if not isinstance(text, str):
        text = str(text)
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    lines = [line for line in lines if line]
    return "\n".join(lines) or None


def slugify(value: str) -> str:
    """Create a filesystem-safe slug."""
    if not value:
        return "unknown"
    value = value.lower()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    value = value.strip("-")
    return value or "unknown"


def parse_date(value: Optional[str]) -> Optional[str]:
    """Parse human-readable date into ISO-8601 (YYYY-MM) format."""
    if not value:
        return None
    value = value.strip()
    if not value:
        return None
    value_lower = value.lower()
    if value_lower in {"present", "now", "actual"}:
        return "Present"

    # Handle textual descriptors like "Desde 2020" or "2018 a 2021"
    range_match = re.search(r"(19|20)\d{2}\s*[a|-]\s*(present|actual|\d{4})", value, re.IGNORECASE)
    if range_match:
        start_year = range_match.group(0).split("-", 1)[0].split("a", 1)[0].strip()
        return parse_date(start_year)

    desde_match = re.search(r"desde\s+(\w+\s+\d{4}|\d{4})", value, re.IGNORECASE)
    if desde_match:
        return parse_date(desde_match.group(1))

    for fmt in DATE_FORMATS:
        try:
            dt = datetime.strptime(value, fmt)
            return dt.strftime("%Y-%m")
        except ValueError:
            continue

    try:
        dt = date_parser.parse(value, default=datetime(2000, 1, 1))
        return dt.strftime("%Y-%m")
    except (ValueError, TypeError, OverflowError):
        return None


def parse_year(value: Optional[str | int]) -> Optional[int]:
    """Attempt to parse a year from a string."""
    if not value:
        return None
    if isinstance(value, int):
        return value
    value = value.strip()
    if not value:
        return None
    match = re.search(r"(19|20)\d{2}", value)
    if match:
        return int(match.group(0))
    try:
        dt = date_parser.parse(value)
        return dt.year
    except (ValueError, TypeError, OverflowError):
        return None


def now_utc() -> datetime:
    """Return aware UTC datetime."""
    return datetime.now(timezone.utc)


def timestamp_slug() -> str:
    """Return timestamp string safe for filenames."""
    return now_utc().strftime("%Y%m%dT%H%M%SZ")


def hash_identifier(value: str) -> str:
    """Return a short hash suitable for logging without leaking raw data."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def unique_everseen(seq: Sequence[T], key=None) -> List[T]:
    """Return a list with duplicates removed, preserving order."""
    seen = set()
    result: List[T] = []
    for item in seq:
        marker = key(item) if key else item
        if marker in seen:
            continue
        seen.add(marker)
        result.append(item)
    return result


def coalesce(*values: Optional[T]) -> Optional[T]:
    """Return the first truthy value."""
    for value in values:
        if value:
            return value
    return None


def chunk_text(text: str, max_chars: int = 2000) -> List[str]:
    """Split long text into smaller chunks for LLM ingestion."""
    if len(text) <= max_chars:
        return [text]
    chunks = []
    current = []
    current_len = 0
    for paragraph in re.split(r"\n{2,}", text):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        if current_len + len(paragraph) > max_chars and current:
            chunks.append("\n\n".join(current))
            current = [paragraph]
            current_len = len(paragraph)
        else:
            current.append(paragraph)
            current_len += len(paragraph)
    if current:
        chunks.append("\n\n".join(current))
    return chunks


def ensure_list(value: Optional[Iterable[T]]) -> List[T]:
    """Return a list no matter the input."""
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return list(value)
