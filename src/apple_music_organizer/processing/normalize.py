"""Text and genre normalization helpers shared across layers (zero browser deps)."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence

_WHITESPACE_RE = re.compile(r"\s+")

EXCLUDED_GENERIC_GENRES: frozenset[str] = frozenset({"music"})


def normalize_text(value: str) -> str:
    """Normalize Unicode (NFC) and collapse internal whitespace for display safety."""
    return _WHITESPACE_RE.sub(" ", unicodedata.normalize("NFC", value)).strip()


def normalize_key(value: str) -> str:
    """Normalize Unicode (NFKC), collapse whitespace, and casefold for matching."""
    return _WHITESPACE_RE.sub(" ", unicodedata.normalize("NFKC", value)).strip().casefold()


def filter_generic_genres(
    raw_genres: Sequence[str],
    *,
    excluded: frozenset[str] = EXCLUDED_GENERIC_GENRES,
) -> tuple[str, ...]:
    """Remove generic root genre labels (e.g., ``Music``) while preserving display spelling."""
    normalized_excluded = {normalize_key(item) for item in excluded}
    seen: set[str] = set()
    kept: list[str] = []

    for genre in raw_genres:
        cleaned = normalize_text(genre)
        if not cleaned:
            continue
        key = normalize_key(cleaned)
        if key in normalized_excluded or key in seen:
            continue
        seen.add(key)
        kept.append(cleaned)

    return tuple(kept)
