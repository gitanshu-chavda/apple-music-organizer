"""Unit tests for track identity, artist deduplication, and row conversion."""

from __future__ import annotations

from typing import Any

import pytest

from apple_music_organizer.extraction.library_extractor import (
    SourceVerificationError,
    build_composite_key,
    build_song_from_raw_row,
    deduplicate_artists,
    extract_catalog_id,
    parse_duration_ms,
    verify_favourite_songs_source,
)


def test_extract_catalog_id_parses_storefront_paths() -> None:
    assert extract_catalog_id("/in/song/neon-skyline/900000101", "song") == "900000101"
    assert extract_catalog_id("/us/album/midnight-echo/900000201", "album") == "900000201"
    assert extract_catalog_id("/in/artist/aria-vance/900000301", "artist") == "900000301"
    assert extract_catalog_id("/in/album/midnight-echo/900000201", "song") is None
    assert extract_catalog_id("", "song") is None


def test_parse_duration_ms_handles_mm_ss_and_h_mm_ss() -> None:
    assert parse_duration_ms("3:42") == 222_000
    assert parse_duration_ms("1:02:03") == 3_723_000
    assert parse_duration_ms("3:99") is None
    assert parse_duration_ms("unknown") is None


def test_deduplicate_artists_removes_repeated_links_and_preserves_order() -> None:
    raw_links = [
        {"text": "Aria Vance", "origin": "https://example.test", "path": "/in/artist/aria/10"},
        {"text": "Kael Nova", "origin": "https://example.test", "path": "/in/artist/kael/20"},
        {"text": "Aria Vance", "origin": "https://example.test", "path": "/in/artist/aria/10"},
        {"text": "Kael Nova", "origin": "https://example.test", "path": "/in/artist/kael/20"},
        {"text": "Echo & Drift", "origin": "https://example.test", "path": "/in/artist/echo/30"},
    ]

    credits = deduplicate_artists(raw_links)
    assert [c.name for c in credits] == ["Aria Vance", "Kael Nova", "Echo & Drift"]
    assert [c.artist_id for c in credits] == ["10", "20", "30"]


def test_build_song_with_catalog_id_and_multiple_artists() -> None:
    song = build_song_from_raw_row(
        {
            "title": "Neon Skyline",
            "artist_display": "Aria Vance, Kael Nova",
            "album": "Midnight Echo",
            "duration_text": "3:42",
            "song_links": [
                {"text": "Neon Skyline", "origin": "https://example.test", "path": "/in/song/n/101"}
            ],
            "artist_links": [
                {"text": "Aria Vance", "origin": "https://example.test", "path": "/in/artist/a/1"},
                {"text": "Kael Nova", "origin": "https://example.test", "path": "/in/artist/k/2"},
                {"text": "Aria Vance", "origin": "https://example.test", "path": "/in/artist/a/1"},
            ],
            "album_links": [
                {
                    "text": "Midnight Echo",
                    "origin": "https://example.test",
                    "path": "/in/album/m/501",
                }
            ],
        },
        source_url="https://music.apple.com/library/playlist/p.synthetic?token=drop",
    )

    assert song.track_id == "101"
    assert song.identity_kind == "catalog_id"
    assert song.canonical_key == "catalog:101"
    assert [a.name for a in song.artists] == ["Aria Vance", "Kael Nova"]
    assert song.album_id == "501"
    assert song.duration_ms == 222_000
    assert song.source_url == "https://music.apple.com/library/playlist/p.synthetic"
    assert "weak_identity" not in song.metadata_warnings
    assert "ambiguous_artists" not in song.metadata_warnings
    assert "missing_album_link" not in song.metadata_warnings
    assert "missing_genre" in song.metadata_warnings


def test_build_song_without_links_flags_weak_identity_and_ambiguous_artists() -> None:
    song = build_song_from_raw_row(
        {
            "title": "Night Pulse",
            "artist_display": "Kai, Luna feat. Sol",
            "album": "After Hours",
            "duration_text": "3:11",
            "song_links": [],
            "artist_links": [],
            "album_links": [],
        }
    )

    assert song.track_id is None
    assert song.identity_kind == "weak_identity"
    assert song.canonical_key.startswith("weak:")
    # Must NOT split combined artist string heuristically.
    assert [a.name for a in song.artists] == ["Kai, Luna feat. Sol"]
    assert "weak_identity" in song.metadata_warnings
    assert "ambiguous_artists" in song.metadata_warnings
    assert "missing_album_link" in song.metadata_warnings
    assert "missing_genre" in song.metadata_warnings


def test_build_composite_key_distinguishes_album_and_duration() -> None:
    k1 = build_composite_key("Echo", "Mira K", "Album A", "3:00")
    k2 = build_composite_key("Echo", "Mira K", "Album B", "3:00")
    k3 = build_composite_key("Echo", "Mira K", "Album A", "3:30")
    assert len({k1, k2, k3}) == 3


class _FakeVerifyPage:
    def __init__(self, cached_url: str, payload: dict[str, Any]) -> None:
        self.url = cached_url
        self._payload = payload

    def evaluate(self, _script: str) -> dict[str, Any]:
        return self._payload


def test_verify_source_accepts_live_playlist_url_over_stale_page_url() -> None:
    page = _FakeVerifyPage(
        cached_url="https://music.apple.com/in/home",
        payload={
            "liveUrl": "https://music.apple.com/library/playlist/p.synthetic?l=en",
            "heading": "Favourite Songs",
            "hasHeader": True,
            "rowCount": 50,
        },
    )
    assert verify_favourite_songs_source(page) == (
        "https://music.apple.com/library/playlist/p.synthetic"
    )


def test_verify_source_accepts_spa_home_only_when_tracklist_is_rendered() -> None:
    ready_page = _FakeVerifyPage(
        cached_url="https://music.apple.com/in/home",
        payload={
            "liveUrl": "https://music.apple.com/in/home",
            "heading": "Favourite Songs",
            "hasHeader": True,
            "rowCount": 12,
        },
    )
    assert verify_favourite_songs_source(ready_page) == "https://music.apple.com/in/home"

    home_only = _FakeVerifyPage(
        cached_url="https://music.apple.com/in/home",
        payload={
            "liveUrl": "https://music.apple.com/in/home",
            "heading": "Favourite Songs",
            "hasHeader": False,
            "rowCount": 0,
        },
    )
    with pytest.raises(SourceVerificationError, match="Favourite Songs"):
        verify_favourite_songs_source(home_only)
