"""Artist normalization and grouping without naive heuristic splitting."""

from __future__ import annotations

from collections.abc import Sequence

from apple_music_organizer.models.song import Song
from apple_music_organizer.processing.normalize import normalize_key, normalize_text


def normalize_artists(song: Song) -> list[str]:
    """Return deduplicated credited artist display names preserving original spelling.

    Deduplication checks numeric ``artist_id`` first, then normalized name.
    Combined strings are never split heuristically on commas, ampersands, or ``feat.``.
    """
    seen: set[str] = set()
    names: list[str] = []

    for credit in song.artists:
        display = normalize_text(credit.name)
        if not display:
            continue
        key = f"id:{credit.artist_id}" if credit.artist_id else f"name:{normalize_key(display)}"
        if key in seen:
            continue
        seen.add(key)
        names.append(display)

    return names


def group_by_artist(songs: Sequence[Song]) -> dict[str, list[Song]]:
    """Group songs by every credited artist (sorted deterministically by artist name).

    Multi-artist collaborations appear in every credited artist's list.
    Duplicate track entries within an artist group are prevented via ``canonical_key``.
    """
    buckets: dict[str, list[Song]] = {}
    canonical_display: dict[str, str] = {}
    seen_tracks: dict[str, set[str]] = {}

    for song in songs:
        track_key = song.canonical_key
        for artist_name in normalize_artists(song):
            bucket_key = normalize_key(artist_name)
            if bucket_key not in canonical_display:
                canonical_display[bucket_key] = artist_name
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
