"""Exact and broad genre grouping with generic-label filtering and unmapped reporting."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from apple_music_organizer.models.groups import UnmappedGenreEntry
from apple_music_organizer.models.song import Song
from apple_music_organizer.processing.genre_mapping import (
    map_to_broad_genres,
    normalize_genre_mapping,
)
from apple_music_organizer.processing.normalize import (
    EXCLUDED_GENERIC_GENRES,
    filter_generic_genres,
    normalize_key,
    normalize_text,
)

UNKNOWN_GENRE_LABEL = "Unknown Genre"


def effective_exact_genres(
    song: Song,
    *,
    excluded: frozenset[str] = EXCLUDED_GENERIC_GENRES,
) -> list[str]:
    """Return filtered exact genres for grouping, defaulting to ``Unknown Genre``."""
    source = song.genres if song.genres else song.raw_genres
    filtered = filter_generic_genres(source, excluded=excluded)
    if not filtered:
        return [UNKNOWN_GENRE_LABEL]
    return list(filtered)


def group_by_exact_genre(
    songs: Sequence[Song],
    *,
    excluded: frozenset[str] = EXCLUDED_GENERIC_GENRES,
) -> dict[str, list[Song]]:
    """Group songs by exact Apple Music genre (excluding generic labels like ``Music``).

    Songs without any reliable non-generic genre are placed in ``Unknown Genre``.
    Multi-genre songs appear in every matching exact genre group without duplicates.
    """
    buckets: dict[str, list[Song]] = {}
    canonical_display: dict[str, str] = {}
    seen_tracks: dict[str, set[str]] = {}

    for song in songs:
        track_key = song.canonical_key
        for genre in effective_exact_genres(song, excluded=excluded):
            display = normalize_text(genre)
            bucket_key = normalize_key(display)
            if bucket_key not in canonical_display:
                canonical_display[bucket_key] = display
                buckets[bucket_key] = []
                seen_tracks[bucket_key] = set()
            if track_key in seen_tracks[bucket_key]:
                continue
            seen_tracks[bucket_key].add(track_key)
            buckets[bucket_key].append(song)

    return {
        canonical_display[key]: buckets[key]
        for key in sorted(canonical_display, key=lambda k: canonical_display[k].casefold())
    }


def group_by_broad_genre(
    songs: Sequence[Song],
    genre_mapping: Mapping[str, Sequence[str]],
    *,
    excluded: frozenset[str] = EXCLUDED_GENERIC_GENRES,
) -> tuple[dict[str, list[Song]], list[UnmappedGenreEntry]]:
    """Group songs into broad genre categories using an editable mapping.

    Returns ``(broad_groups, unmapped_genre_entries)``. Unmapped non-generic exact
    genres are reported for review and never guessed.
    """
    normalized_mapping = normalize_genre_mapping(genre_mapping)
    buckets: dict[str, list[Song]] = {}
    canonical_display: dict[str, str] = {}
    seen_tracks: dict[str, set[str]] = {}
    unmapped_counts: dict[str, set[str]] = {}
    unmapped_display: dict[str, str] = {}

    for song in songs:
        track_key = song.canonical_key
        for exact_genre in effective_exact_genres(song, excluded=excluded):
            if normalize_key(exact_genre) == normalize_key(UNKNOWN_GENRE_LABEL):
                continue
            broad_labels = map_to_broad_genres(exact_genre, normalized_mapping)
            if not broad_labels:
                u_key = normalize_key(exact_genre)
                unmapped_display.setdefault(u_key, exact_genre)
                unmapped_counts.setdefault(u_key, set()).add(track_key)
                continue
            for broad_label in broad_labels:
                b_key = normalize_key(broad_label)
                if b_key not in canonical_display:
                    canonical_display[b_key] = broad_label
                    buckets[b_key] = []
                    seen_tracks[b_key] = set()
                if track_key in seen_tracks[b_key]:
                    continue
                seen_tracks[b_key].add(track_key)
                buckets[b_key].append(song)

    broad_groups = {
        canonical_display[key]: buckets[key]
        for key in sorted(canonical_display, key=lambda k: canonical_display[k].casefold())
    }
    unmapped_entries = [
        UnmappedGenreEntry(
            genre=unmapped_display[key],
            normalized_genre=key,
            track_count=len(unmapped_counts[key]),
        )
        for key in sorted(unmapped_counts, key=lambda k: (-len(unmapped_counts[k]), k))
    ]
    return broad_groups, unmapped_entries
