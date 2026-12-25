"""Read-only DOM inspection, collection extraction, and album genre enrichment."""

from apple_music_organizer.extraction.dom_probe import (
    DomProbeReport,
    probe_page,
    render_feasibility_markdown,
    write_feasibility_report,
)
from apple_music_organizer.extraction.genre_enricher import (
    enrich_songs_with_genres,
    parse_album_genre_json_ld,
    parse_album_subtitle_genre,
    select_album_genres,
)
from apple_music_organizer.extraction.library_extractor import (
    ExtractionError,
    SourceVerificationError,
    build_composite_key,
    build_song_from_raw_row,
    deduplicate_artists,
    extract_catalog_id,
    extract_collection,
    parse_duration_ms,
    verify_favourite_songs_source,
)
from apple_music_organizer.processing.normalize import (
    EXCLUDED_GENERIC_GENRES,
    filter_generic_genres,
)

__all__ = [
    "EXCLUDED_GENERIC_GENRES",
    "DomProbeReport",
    "ExtractionError",
    "SourceVerificationError",
    "build_composite_key",
    "build_song_from_raw_row",
    "deduplicate_artists",
    "enrich_songs_with_genres",
    "extract_catalog_id",
    "extract_collection",
    "filter_generic_genres",
    "parse_album_genre_json_ld",
    "parse_album_subtitle_genre",
    "parse_duration_ms",
    "probe_page",
    "render_feasibility_markdown",
    "select_album_genres",
    "verify_favourite_songs_source",
    "write_feasibility_report",
]
