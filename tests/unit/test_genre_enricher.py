"""Unit tests for album genre parsing, fallback, generic filtering, and caching."""

from __future__ import annotations

from typing import Any

from apple_music_organizer.extraction.genre_enricher import (
    enrich_songs_with_genres,
    filter_generic_genres,
    parse_album_genre_json_ld,
    parse_album_subtitle_genre,
    select_album_genres,
)
from apple_music_organizer.models.song import (
    SCHEMA_VERSION,
    AlbumMetadata,
    ArtistCredit,
    CollectionExport,
    ExtractionStats,
    Song,
)


def _make_song(track_id: str, album_id: str | None, album_url: str | None) -> Song:
    return Song(
        track_id=track_id,
        composite_key=f"song-{track_id}|artist|album|3:00",
        identity_kind="catalog_id",
        title=f"Track {track_id}",
        artists=(ArtistCredit(name="Aria Vance", artist_id="1"),),
        artist_display="Aria Vance",
        album="Midnight Echo",
        album_id=album_id,
        album_url=album_url,
        song_url=f"https://example.test/in/song/t/{track_id}",
        duration_ms=180_000,
        duration_text="3:00",
        raw_genres=(),
        genres=(),
        genre_source=None,
        source="Favourite Songs",
        source_url="https://music.apple.com/library/playlist/p.synthetic",
        metadata_warnings=("missing_genre",),
    )


def test_parse_album_genre_json_ld_handles_arrays_strings_and_invalid_json() -> None:
    blocks = [
        "not valid json",
        {
            "@type": "MusicComposition",
            "genre": ["Ignored"],
        },
        '{"@type": "MusicAlbum", "genre": ["Alternative", "Music", "Rock", "Indie Rock", "rock"]}',
        '{"@type": ["MusicAlbum"], "genre": "Electronic"}',
    ]

    assert parse_album_genre_json_ld(blocks) == (
        "Alternative",
        "Music",
        "Rock",
        "Indie Rock",
        "Electronic",
    )


def test_parse_album_subtitle_genre_handles_narrow_nbsp_and_bullets() -> None:
    assert (
        parse_album_subtitle_genre(["Album Title", "Alternative\u202f·\u202f2026"]) == "Alternative"
    )
    assert parse_album_subtitle_genre(["Hip-Hop/Rap\xa0•\xa02013"]) == "Hip-Hop/Rap"
    assert parse_album_subtitle_genre(["21 songs, 45 minutes"]) is None


def test_select_album_genres_prefers_json_ld_then_subtitle_then_none() -> None:
    raw, source, subtitle = select_album_genres(
        ['{"@type":"MusicAlbum","genre":["Alternative","Music","Indie Rock"]}'],
        ["Alternative · 2026"],
    )
    assert raw == ("Alternative", "Music", "Indie Rock")
    assert source == "json_ld"
    assert subtitle == "Alternative"

    raw_fb, source_fb, subtitle_fb = select_album_genres([], ["Electropop · 2025"])
    assert raw_fb == ("Electropop",)
    assert source_fb == "subtitle"
    assert subtitle_fb == "Electropop"

    assert select_album_genres([], ["No year here"]) == ((), "none", None)


def test_filter_generic_genres_excludes_music_case_insensitively() -> None:
    assert filter_generic_genres(["Alternative", "Music", "music", "Indie Rock"]) == (
        "Alternative",
        "Indie Rock",
    )
    assert filter_generic_genres(["Music"]) == ()


class _FakeTab:
    def __init__(self, responses: dict[str, dict[str, Any]]) -> None:
        self._responses = responses
        self.visited_urls: list[str] = []
        self.url = ""
        self.closed = False

    def goto(self, url: str, **_: Any) -> None:
        self.url = url
        self.visited_urls.append(url)

    def wait_for_timeout(self, _ms: int) -> None:
        return None

    def evaluate(self, _script: str, _arg: Any = None) -> Any:
        return self._responses[self.url]

    def close(self) -> None:
        self.closed = True


class _FakeContext:
    def __init__(self, tab: _FakeTab) -> None:
        self._tab = tab

    def new_page(self) -> _FakeTab:
        return self._tab


def test_enrich_songs_caches_album_by_id_and_preserves_raw_genres() -> None:
    album_url = "https://example.test/in/album/midnight-echo/800001"
    song_1 = _make_song("101", "800001", album_url)
    song_2 = _make_song("102", "800001", album_url)

    tab = _FakeTab(
        {
            album_url: {
                "jsonLd": ['{"@type":"MusicAlbum","genre":["Alternative","Music","Indie Rock"]}'],
                "subtitleLines": ["Alternative · 2026"],
            }
        }
    )
    cache: dict[str, AlbumMetadata] = {}
    export = CollectionExport(
        schema_version=SCHEMA_VERSION,
        captured_at_utc="2026-12-25T18:00:00+00:00",
        source_collection="Favourite Songs",
        source_url="https://music.apple.com/library/playlist/p.synthetic",
        stats=ExtractionStats(2, 0, 2, 2, 0, 0, 0, 2, 1, "bottom_stable_4_checks", None, ()),
        songs=(song_1, song_2),
    )

    enriched, fetched_count = enrich_songs_with_genres(
        _FakeContext(tab),
        export,
        cache,
        delay_ms=0,
    )

    # Album must only be fetched ONCE even though two songs share album ID 800001.
    assert fetched_count == 1
    assert tab.visited_urls == [album_url]
    assert tab.closed is True
    for song in enriched.songs:
        assert song.raw_genres == ("Alternative", "Music", "Indie Rock")
        assert song.genres == ("Alternative", "Indie Rock")
        assert song.genre_source == "json_ld"
        assert "missing_genre" not in song.metadata_warnings
