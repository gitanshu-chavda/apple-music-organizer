"""Editable exact-to-broad genre mapping loader and matcher."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path

from apple_music_organizer.processing.normalize import normalize_key, normalize_text


def load_genre_mapping(path: Path) -> dict[str, list[str]]:
    """Load an editable JSON mapping of ``exact_genre -> [broad_categories...]``."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Expected JSON object in genre mapping file: {path}")

    mapping: dict[str, list[str]] = {}
    for exact, broad_values in raw.items():
        if not isinstance(exact, str) or not isinstance(broad_values, list):
            raise ValueError(f"Invalid mapping entry for {exact!r} in {path}")
        cleaned_broad = [
            normalize_text(item) for item in broad_values if isinstance(item, str) and item.strip()
        ]
        mapping[normalize_text(exact)] = cleaned_broad
    return mapping


def normalize_genre_mapping(
    raw_mapping: Mapping[str, Sequence[str]],
) -> dict[str, tuple[str, ...]]:
    """Index exact genre keys case/whitespace-insensitively, keeping canonical broad labels."""
    normalized: dict[str, tuple[str, ...]] = {}
    for exact_label, broad_labels in raw_mapping.items():
        key = normalize_key(exact_label)
        if not key:
            continue
        seen: set[str] = set()
        canonical_broad: list[str] = []
        for label in broad_labels:
            cleaned = normalize_text(label)
            if not cleaned:
                continue
            label_key = normalize_key(cleaned)
            if label_key in seen:
                continue
            seen.add(label_key)
            canonical_broad.append(cleaned)
        normalized[key] = tuple(canonical_broad)
    return normalized


def map_to_broad_genres(
    exact_genre: str,
    normalized_mapping: Mapping[str, tuple[str, ...]],
) -> tuple[str, ...]:
    """Return canonical broad genre categories for ``exact_genre`` (empty if unmapped)."""
    key = normalize_key(exact_genre)
    return normalized_mapping.get(key, ())
