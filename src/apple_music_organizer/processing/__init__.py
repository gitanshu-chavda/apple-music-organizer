"""Pure normalization, genre mapping, and grouping logic (zero browser dependencies)."""

from apple_music_organizer.processing.artist_grouper import (
    group_by_artist,
    normalize_artists,
)
from apple_music_organizer.processing.genre_grouper import (
    UNKNOWN_GENRE_LABEL,
    effective_exact_genres,
    group_by_broad_genre,
    group_by_exact_genre,
)
from apple_music_organizer.processing.genre_mapping import (
    load_genre_mapping,
    map_to_broad_genres,
    normalize_genre_mapping,
)
from apple_music_organizer.processing.normalize import normalize_key, normalize_text

__all__ = [
    "UNKNOWN_GENRE_LABEL",
    "effective_exact_genres",
    "group_by_artist",
    "group_by_broad_genre",
    "group_by_exact_genre",
    "load_genre_mapping",
    "map_to_broad_genres",
    "normalize_artists",
    "normalize_genre_mapping",
    "normalize_key",
    "normalize_text",
]
