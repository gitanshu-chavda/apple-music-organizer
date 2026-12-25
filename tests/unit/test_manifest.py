"""Unit tests for AMO playlist ownership manifest persistence and verification."""

from __future__ import annotations

from pathlib import Path

from apple_music_organizer.storage.manifest import (
    ManifestPlaylist,
    empty_manifest,
    find_owned_playlist_by_name,
    load_sync_manifest,
    record_playlist_state,
    save_sync_manifest,
    verify_playlist_ownership,
)


def test_manifest_round_trip_and_ownership_checks(tmp_path: Path) -> None:
    manifest_path = tmp_path / "data" / "sync_manifest.json"
    manifest = load_sync_manifest(manifest_path)
    assert manifest.playlists == {}

    owned_entry = ManifestPlaylist(
        playlist_id="p.synthetic001",
        name="AMO - Artist - Aria Vance",
        url="https://music.apple.com/in/library/playlist/p.synthetic001",
        created_by="amo-phase4",
        owned=True,
        verified_track_ids=("900000101",),
        verified_row_count=1,
        last_synced_utc="2026-12-26T00:00:00+00:00",
    )
    unowned_entry = ManifestPlaylist(
        playlist_id="p.personal999",
        name="AMO - Artist - Kael Nova",
        url="https://music.apple.com/in/library/playlist/p.personal999",
        created_by="user",
        owned=False,
        verified_track_ids=(),
        verified_row_count=0,
        last_synced_utc="2026-12-26T00:00:00+00:00",
    )

    manifest = record_playlist_state(empty_manifest(), owned_entry)
    manifest = record_playlist_state(manifest, unowned_entry)
    save_sync_manifest(manifest_path, manifest)

    reloaded = load_sync_manifest(manifest_path)
    assert find_owned_playlist_by_name(reloaded, "amo - artist - aria vance") == owned_entry
    assert find_owned_playlist_by_name(reloaded, "AMO - Artist - Kael Nova") is None
    assert verify_playlist_ownership(
        reloaded,
        playlist_id="p.synthetic001",
        expected_name="AMO - Artist - Aria Vance",
    )
    assert not verify_playlist_ownership(
        reloaded,
        playlist_id="p.synthetic001",
        expected_name="AMO - Artist - Someone Else",
    )
    assert not verify_playlist_ownership(
        reloaded,
        playlist_id="p.personal999",
        expected_name="AMO - Artist - Kael Nova",
    )
