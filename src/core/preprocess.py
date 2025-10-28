"""Deterministic preprocessing utilities for source texts."""

from __future__ import annotations

import re
from typing import Dict, Tuple

from . import utils


HEADER_FOOTER_PATTERN = re.compile(
    r"(?m)^(Page \d+ of \d+|Confidential|Curriculum Vitae)\s*$"
)


def _strip_headers_footers(text: str) -> str:
    return HEADER_FOOTER_PATTERN.sub("", text)


def _normalize_whitespace(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\t", "    ", text)
    text = re.sub(r"\u00a0", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _collapse_repeated_lines(text: str) -> str:
    lines = text.splitlines()
    seen = set()
    deduped = []
    for line in lines:
        key = line.strip().lower()
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        deduped.append(line)
    return "\n".join(deduped)


def _detect_language(text: str) -> str:
    spanish_markers = sum(
        text.lower().count(token)
        for token in ["á", "é", "í", "ó", "ú", "ñ", "¿", "¡"]
    )
    english_markers = sum(
        text.lower().count(token) for token in ["the ", "and ", "experience", "education"]
    )
    if spanish_markers >= english_markers:
        return "es"
    return "en"


TRANSCRIPT_LINE = re.compile(
    r"^\s*([A-Za-zÁÉÍÓÚÜÑÄËÏÖÜáéíóúüñ .]{2,40})\s*:\s*(.+)$"
)


def _normalize_transcript(text: str) -> str:
    """Ensure transcript speaker turns are consistently formatted."""
    lines = []
    transcript_lines = 0
    turno_index = 1
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            lines.append("")
            continue

        match = TRANSCRIPT_LINE.match(raw_line)
        if match:
            speaker = match.group(1).strip()
            content = match.group(2).strip()
            if content:
                transcript_lines += 1
                speaker_clean = utils.clean_string(speaker) or "Orador"
                content_clean = utils.normalize_multiline(content) or ""
                if content_clean:
                    lines.append(f"{speaker_clean}: {content_clean}")
            continue

        # Handle bullet-style dialogue "- text" or "• text"
        bullet_match = re.match(r"^[-•]\s+(.*)$", stripped)
        if bullet_match:
            content = utils.normalize_multiline(bullet_match.group(1))
            if content:
                transcript_lines += 1
                lines.append(f"Turno {turno_index}: {content}")
                turno_index += 1
            continue

        # Handle timestamp-prefixed lines "[00:01] text"
        timestamp_match = re.match(r"^\[[^\]]+\]\s*(.+)$", stripped)
        if timestamp_match:
            content = utils.normalize_multiline(timestamp_match.group(1))
            if content:
                transcript_lines += 1
                lines.append(f"Turno {turno_index}: {content}")
                turno_index += 1
            continue

        lines.append(raw_line)

    if transcript_lines >= 3:
        return "\n".join(lines)
    return text


def preprocess_source_text(source_name: str, raw_text: str) -> Tuple[str, Dict]:
    """Apply deterministic preprocessing and return clean text + metadata."""
    if not raw_text:
        return "", {"language": "unknown", "source": source_name}

    text = raw_text
    text = _strip_headers_footers(text)
    text = _collapse_repeated_lines(text)
    text = _normalize_whitespace(text)
    text = _normalize_transcript(text)

    metadata = {
        "source": source_name,
        "language": _detect_language(text),
        "length": len(text),
    }
    return text, metadata
