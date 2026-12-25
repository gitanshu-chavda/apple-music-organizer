"""Unit tests for atomic JSON/CSV persistence and album genre cache round-trips."""

from __future__ import annotations

from pathlib import Path

from apple_music_organizer.models.song import AlbumMetadata
from apple_music_organizer.storage.json_store import (
    load_album_cache,
    load_collection_export,
    save_album_cache,
    save_collection_export,
    write_csv_atomic,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_collection_export_round_trip_is_atomic(tmp_path: Path) -> None:
    fixture = PROJECT_ROOT / "fixtures" / "synthetic" / "sample_favorites.json"
    export = load_collection_export(fixture)

    target = tmp_path / "data" / "favorites.json"
    save_collection_export(target, export)
    reloaded = load_collection_export(target)

    assert reloaded == export
    assert [p.name for p in target.parent.iterdir()] == ["favorites.json"]


def test_album_cache_round_trip(tmp_path: Path) -> None:
    cache_path = tmp_path / "data" / "album_genre_cache.json"
    assert load_album_cache(cache_path) == {}

    cache = {
        "800001": AlbumMetadata(
            album_id="800001",
            album_url="https://example.test/album/800001",
            raw_genres=("Alternative", "Music", "Indie Rock"),
            source="json_ld",
            fetched_at_utc="2026-12-25T18:00:00+00:00",
            subtitle_text="Alternative",
        )
    }
    save_album_cache(cache_path, cache)
    assert load_album_cache(cache_path) == cache


def test_write_csv_atomic_creates_clean_file(tmp_path: Path) -> None:
    csv_path = tmp_path / "reports" / "out.csv"
    write_csv_atomic(csv_path, ("col_a", "col_b"), [("hello", 1), ("world", 2)])

    lines = csv_path.read_text(encoding="utf-8").splitlines()
    assert lines == ["col_a,col_b", "hello,1", "world,2"]
