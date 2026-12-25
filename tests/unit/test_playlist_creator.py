"""Unit tests for Phase 4 sync planning, conflict protection, and idempotency."""

from __future__ import annotations

from pathlib import Path

from apple_music_organizer.models.groups import OrganizationPlan, PlaylistProposal
from apple_music_organizer.models.song import ArtistCredit, Song
from apple_music_organizer.playlists.playlist_creator import (
    build_sync_plan,
    render_sync_plan,
    write_sync_report_csv,
)
from apple_music_organizer.storage.manifest import (
    ManifestPlaylist,
    empty_manifest,
    record_playlist_state,
)


def _song(track_id: str | None, title: str, artist: str) -> Song:
    return Song(
        track_id=track_id,
        composite_key=f"{title.lower()}|{artist.lower()}|album|3:00",
        identity_kind="catalog_id" if track_id else "weak_identity",
        title=title,
        artists=(ArtistCredit(name=artist, artist_id="1" if track_id else None),),
        artist_display=artist,
        album="Album",
        album_id="a1" if track_id else None,
        album_url="https://example.test/album/1" if track_id else None,
        song_url=f"https://example.test/song/{track_id}" if track_id else None,
        duration_ms=180_000,
        duration_text="3:00",
        raw_genres=("Electropop",),
        genres=("Electropop",),
        genre_source="json_ld",
        source="Favourite Songs",
        source_url="https://music.apple.com/in/library/playlist/p.synthetic",
        metadata_warnings=() if track_id else ("weak_identity", "ambiguous_artists"),
    )


def test_build_sync_plan_handles_create_update_idempotent_conflict_and_weak_only() -> None:
    s1 = _song("101", "Neon Skyline", "Aria Vance")
    s2 = _song("102", "Starlight", "Aria Vance")
    s_weak = _song(None, "Local Track", "Unknown")
    songs_by_key = {s.canonical_key: s for s in (s1, s2, s_weak)}

    plan = OrganizationPlan(
        schema_version="1.0",
        generated_at_utc="2026-12-26T00:00:00+00:00",
        source_track_count=3,
        artist_groups=(
            PlaylistProposal(
                name="AMO - Artist - Aria Vance",
                category="artist",
                label="Aria Vance",
                track_keys=(s1.canonical_key, s2.canonical_key),
                weak_identity_count=0,
            ),
            PlaylistProposal(
                name="AMO - Artist - Conflict Artist",
                category="artist",
                label="Conflict Artist",
                track_keys=(s1.canonical_key,),
                weak_identity_count=0,
            ),
            PlaylistProposal(
                name="AMO - Artist - New Artist",
                category="artist",
                label="New Artist",
                track_keys=(s2.canonical_key,),
                weak_identity_count=0,
            ),
            PlaylistProposal(
                name="AMO - Artist - Weak Only",
                category="artist",
                label="Weak Only",
                track_keys=(s_weak.canonical_key,),
                weak_identity_count=1,
            ),
        ),
        exact_genre_groups=(),
        broad_genre_groups=(),
        unmapped_genres=(),
        missing_genre_keys=(),
        weak_identity_keys=(s_weak.canonical_key,),
        ambiguous_artist_keys=(s_weak.canonical_key,),
        unresolved_records=(),
    )

    # First run: Aria Vance owned with 101 only -> add 102; Conflict exists unowned -> skip!
    manifest = record_playlist_state(
        empty_manifest(),
        ManifestPlaylist(
            playlist_id="p.owned1",
            name="AMO - Artist - Aria Vance",
            url="https://music.apple.com/in/library/playlist/p.owned1",
            created_by="amo-phase4",
            owned=True,
            verified_track_ids=("101",),
            verified_row_count=1,
            last_synced_utc="2026-12-26T00:00:00+00:00",
        ),
    )

    sync_plan = build_sync_plan(
        plan,
        songs_by_key,
        manifest,
        existing_ui_names={"AMO - Artist - Conflict Artist"},
    )
    by_name = {a.playlist_name: a for a in sync_plan.actions}
    assert by_name["AMO - Artist - Aria Vance"].action == "add_tracks"
    assert by_name["AMO - Artist - Aria Vance"].track_ids_to_add == ("102",)
    assert by_name["AMO - Artist - Conflict Artist"].action == "skip_conflict_unowned"
    assert by_name["AMO - Artist - New Artist"].action == "create_playlist"
    assert by_name["AMO - Artist - New Artist"].track_ids_to_add == ("102",)
    assert by_name["AMO - Artist - Weak Only"].action == "skip_no_catalog_tracks"

    rendered = render_sync_plan(sync_plan)
    assert "skip_conflict_unowned" in rendered
    assert "create_playlist" in rendered

    # Idempotent second run after 102 is recorded in manifest -> skip_up_to_date!
    manifest_after = record_playlist_state(
        manifest,
        ManifestPlaylist(
            playlist_id="p.owned1",
            name="AMO - Artist - Aria Vance",
            url="https://music.apple.com/in/library/playlist/p.owned1",
            created_by="amo-phase4",
            owned=True,
            verified_track_ids=("101", "102"),
            verified_row_count=2,
            last_synced_utc="2026-12-26T00:05:00+00:00",
        ),
    )
    plan_2 = build_sync_plan(plan, songs_by_key, manifest_after)
    by_name_2 = {a.playlist_name: a for a in plan_2.actions}
    assert by_name_2["AMO - Artist - Aria Vance"].action == "skip_up_to_date"
    assert by_name_2["AMO - Artist - Aria Vance"].track_ids_to_add == ()


def test_write_sync_report_csv(tmp_path: Path) -> None:
    from apple_music_organizer.playlists.playlist_creator import SyncActionResult

    out = write_sync_report_csv(
        tmp_path / "reports" / "sync_report.csv",
        [
            SyncActionResult(
                playlist_name="AMO - Artist - Aria Vance",
                action="create_playlist",
                status="success",
                playlist_id="p.owned1",
                added_count=1,
                failed_track_ids=(),
                verified_row_count=1,
                message="ok",
            )
        ],
    )
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("playlist_name,action,status,playlist_id")
    assert "AMO - Artist - Aria Vance,create_playlist,success,p.owned1,1" in lines[1]
