"""Safe Playwright integration tests for lazy-scrolling extraction and album genre reads.

Runs strictly against local synthetic HTML fixtures — never touches Apple Music.
"""

from __future__ import annotations

from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api")

from apple_music_organizer.extraction.genre_enricher import (  # noqa: E402
    enrich_songs_with_genres,
)
from apple_music_organizer.extraction.library_extractor import (  # noqa: E402
    SourceVerificationError,
    extract_collection,
)
from apple_music_organizer.models.song import (  # noqa: E402
    SCHEMA_VERSION,
    AlbumMetadata,
    ArtistCredit,
    CollectionExport,
    ExtractionStats,
    Song,
)

FIXTURES_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "synthetic"


@pytest.mark.browser
def test_incremental_scroll_extracts_lazy_loaded_fixture_and_deduplicates() -> None:
    fixture = FIXTURES_DIR / "sample_lazy_collection.html"
    assert fixture.exists()

    with playwright.sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            page.goto(fixture.as_uri(), wait_until="domcontentloaded")
            export = extract_collection(
                page,
                step_ratio=0.8,
                settle_ms=150,
                stable_checks_required=3,
                max_steps=20,
            )
        finally:
            browser.close()

    # Batch 1 (5) + lazy-loaded Batch 2 (2) = 7 unique tracks.
    assert export.stats.unique_track_count == 7
    assert export.stats.duplicate_sightings > 0
    assert export.stats.catalog_id_count == 5
    assert export.stats.weak_identity_count == 2
    assert export.stats.ambiguous_artist_count == 2
    assert export.stats.stopped_reason == "bottom_stable_3_checks"
    assert export.stats.displayed_total_count is None
    assert any("does not display a total song count" in note for note in export.stats.limitations)

    by_title = {song.title: song for song in export.songs}
    # Duplicate artist anchors in DOM must be deduplicated cleanly.
    assert [a.name for a in by_title["Neon Skyline"].artists] == ["Aria Vance", "Kael Nova"]
    # Partial row past batch 1 keeps song/artist IDs and marks missing_album_link.
    velvet = by_title["Velvet Circuit"]
    assert velvet.track_id == "1006"
    assert velvet.album_url is None
    assert "missing_album_link" in velvet.metadata_warnings
    # Unlinked row flags weak_identity and ambiguous_artists.
    glass = by_title["Glass Signal"]
    assert glass.identity_kind == "weak_identity"
    assert [a.name for a in glass.artists] == ["Kai, Luna"]
    assert "ambiguous_artists" in glass.metadata_warnings


@pytest.mark.browser
def test_source_verification_rejects_non_favourite_songs_page() -> None:
    fixture = FIXTURES_DIR / "sample_album_jsonld.html"
    with playwright.sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto(fixture.as_uri(), wait_until="domcontentloaded")
            with pytest.raises(SourceVerificationError, match="Favourite Songs"):
                extract_collection(page, settle_ms=0, stable_checks_required=3)
        finally:
            browser.close()


@pytest.mark.browser
def test_album_genre_enrichment_json_ld_subtitle_fallback_and_2hop_with_cache() -> None:
    album_jsonld = (FIXTURES_DIR / "sample_album_jsonld.html").as_uri()
    song_2hop = (FIXTURES_DIR / "sample_song_to_album.html").as_uri()

    songs = (
        Song(
            track_id="1",
            composite_key="a|aria|midnight|3:00",
            identity_kind="catalog_id",
            title="Track A",
            artists=(ArtistCredit(name="Aria Vance", artist_id="1"),),
            artist_display="Aria Vance",
            album="Midnight Echo",
            album_id="2001",
            album_url=album_jsonld,
            song_url=None,
            duration_ms=180_000,
            duration_text="3:00",
            raw_genres=(),
            genres=(),
            genre_source=None,
            source="Favourite Songs",
            source_url="file://<local-fixture>",
            metadata_warnings=("missing_genre",),
        ),
        Song(
            track_id="2",
            composite_key="b|aria|midnight|3:10",
            identity_kind="catalog_id",
            title="Track B",
            artists=(ArtistCredit(name="Aria Vance", artist_id="1"),),
            artist_display="Aria Vance",
            album="Midnight Echo",
            album_id="2001",
            album_url=album_jsonld,
            song_url=None,
            duration_ms=190_000,
            duration_text="3:10",
            raw_genres=(),
            genres=(),
            genre_source=None,
            source="Favourite Songs",
            source_url="file://<local-fixture>",
            metadata_warnings=("missing_genre",),
        ),
        Song(
            track_id="3",
            composite_key="c|echo|signal|3:28",
            identity_kind="catalog_id",
            title="Track C",
            artists=(ArtistCredit(name="Echo & Drift", artist_id="4"),),
            artist_display="Echo & Drift",
            album="Signal Bloom",
            album_id=None,
            album_url=None,
            song_url=song_2hop,
            duration_ms=208_000,
            duration_text="3:28",
            raw_genres=(),
            genres=(),
            genre_source=None,
            source="Favourite Songs",
            source_url="file://<local-fixture>",
            metadata_warnings=("missing_album_link", "missing_genre"),
        ),
    )
    export = CollectionExport(
        schema_version=SCHEMA_VERSION,
        captured_at_utc="2026-12-25T18:00:00+00:00",
        source_collection="Favourite Songs",
        source_url="file://<local-fixture>",
        stats=ExtractionStats(3, 0, 3, 3, 0, 0, 1, 3, 1, "bottom_stable_3_checks", None, ()),
        songs=songs,
    )
    cache: dict[str, AlbumMetadata] = {}

    with playwright.sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            context = browser.new_context()
            enriched, fetched_albums = enrich_songs_with_genres(
                context,
                export,
                cache,
                delay_ms=0,
            )
            context.close()
        finally:
            browser.close()

    # Track A & B share album_id=2001 (1 fetch), Track C resolves 2-hop to subtitle album (1 fetch).
    assert fetched_albums == 2
    assert len(cache) == 2

    track_a, track_b, track_c = enriched.songs
    assert track_a.raw_genres == ("Alternative", "Music", "Rock", "Indie Rock")
    assert track_a.genres == ("Alternative", "Rock", "Indie Rock")
    assert track_a.genre_source == "json_ld"
    assert track_b.genres == ("Alternative", "Rock", "Indie Rock")

    assert track_c.raw_genres == ("Electropop",)
    assert track_c.genres == ("Electropop",)
    assert track_c.genre_source == "subtitle"
    assert "missing_genre" not in track_c.metadata_warnings
