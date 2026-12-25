"""Unit tests for artist grouping, genre mapping, generic filtering, and dry-run plans."""

from __future__ import annotations

from pathlib import Path

from apple_music_organizer.models.song import ArtistCredit, Song
from apple_music_organizer.playlists.preview import (
    build_organization_plan,
    render_dry_run_summary,
)
from apple_music_organizer.processing.artist_grouper import group_by_artist, normalize_artists
from apple_music_organizer.processing.genre_grouper import (
    UNKNOWN_GENRE_LABEL,
    group_by_broad_genre,
    group_by_exact_genre,
)
from apple_music_organizer.processing.genre_mapping import load_genre_mapping

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _song(
    *,
    track_id: str | None,
    title: str,
    artists: tuple[ArtistCredit, ...],
    artist_display: str,
    raw_genres: tuple[str, ...] = (),
    genres: tuple[str, ...] = (),
    warnings: tuple[str, ...] = (),
) -> Song:
    return Song(
        track_id=track_id,
        composite_key=f"{title.lower()}|{artist_display.lower()}|album|3:00",
        identity_kind="catalog_id" if track_id else "weak_identity",
        title=title,
        artists=artists,
        artist_display=artist_display,
        album="Album",
        album_id="a1" if track_id else None,
        album_url="https://example.test/album/1" if track_id else None,
        song_url=f"https://example.test/song/{track_id}" if track_id else None,
        duration_ms=180_000,
        duration_text="3:00",
        raw_genres=raw_genres,
        genres=genres,
        genre_source="json_ld" if raw_genres else "none",
        source="Favourite Songs",
        source_url="https://music.apple.com/library/playlist/p.synthetic",
        metadata_warnings=warnings,
    )


def test_artist_grouping_handles_collabs_duplicates_empty_and_ambiguous() -> None:
    collab = _song(
        track_id="1",
        title="Collab Track",
        artists=(
            ArtistCredit(name="Aria Vance", artist_id="10"),
            ArtistCredit(name="Kael Nova", artist_id="20"),
            ArtistCredit(name="Aria Vance", artist_id="10"),
        ),
        artist_display="Aria Vance, Kael Nova",
    )
    empty_artist = _song(
        track_id="2",
        title="Mystery",
        artists=(),
        artist_display="",
        warnings=("ambiguous_artists",),
    )
    ambiguous = _song(
        track_id=None,
        title="Night Pulse",
        artists=(ArtistCredit(name="Kai, Luna"),),
        artist_display="Kai, Luna",
        warnings=("weak_identity", "ambiguous_artists"),
    )

    assert normalize_artists(collab) == ["Aria Vance", "Kael Nova"]
    assert normalize_artists(empty_artist) == []

    # Same track appearing twice in input must not duplicate within an artist group.
    grouped = group_by_artist([collab, collab, empty_artist, ambiguous])
    assert list(grouped.keys()) == ["Aria Vance", "Kael Nova", "Kai, Luna"]
    assert len(grouped["Aria Vance"]) == 1
    assert len(grouped["Kael Nova"]) == 1
    assert len(grouped["Kai, Luna"]) == 1


def test_genre_grouping_handles_multi_genre_generic_unknown_and_unmapped() -> None:
    mapping = load_genre_mapping(PROJECT_ROOT / "config" / "genre_mapping.json")

    multi = _song(
        track_id="1",
        title="Neon",
        artists=(ArtistCredit(name="Aria Vance", artist_id="10"),),
        artist_display="Aria Vance",
        raw_genres=("Electropop", "Dance Pop", "Music"),
        genres=("Electropop", "Dance Pop"),
    )
    unmapped = _song(
        track_id="2",
        title="Wave",
        artists=(ArtistCredit(name="Mira K", artist_id="20"),),
        artist_display="Mira K",
        raw_genres=("Synthwave", "Music"),
        genres=("Synthwave",),
    )
    only_generic = _song(
        track_id="3",
        title="Generic Only",
        artists=(ArtistCredit(name="Solenne", artist_id="30"),),
        artist_display="Solenne",
        raw_genres=("Music",),
        genres=(),
    )
    missing = _song(
        track_id=None,
        title="No Genre",
        artists=(ArtistCredit(name="Aarav Sen"),),
        artist_display="Aarav Sen",
        warnings=("weak_identity", "ambiguous_artists"),
    )

    exact = group_by_exact_genre([multi, unmapped, only_generic, missing])
    assert "Music" not in exact
    assert [s.title for s in exact["Electropop"]] == ["Neon"]
    assert [s.title for s in exact["Dance Pop"]] == ["Neon"]
    assert [s.title for s in exact["Synthwave"]] == ["Wave"]
    assert [s.title for s in exact[UNKNOWN_GENRE_LABEL]] == ["Generic Only", "No Genre"]

    # Case/whitespace normalization for mapping keys.
    broad, unmapped_entries = group_by_broad_genre(
        [multi, unmapped, only_generic, missing],
        {"  electropop  ": ["Electronic"], "dance pop": ["Pop"]},
    )
    assert [s.title for s in broad["Electronic"]] == ["Neon"]
    assert [s.title for s in broad["Pop"]] == ["Neon"]
    assert [(e.genre, e.track_count) for e in unmapped_entries] == [("Synthwave", 1)]

    plan = build_organization_plan([multi, unmapped, only_generic, missing], mapping)
    artist_names = [p.name for p in plan.artist_groups]
    exact_names = [p.name for p in plan.exact_genre_groups]
    broad_names = [p.name for p in plan.broad_genre_groups]

    assert all(name.startswith("AMO - Artist - ") for name in artist_names)
    assert all(name.startswith("AMO - Genre - ") for name in exact_names)
    assert all(name.startswith("AMO - Broad Genre - ") for name in broad_names)
    assert len(plan.weak_identity_keys) == 1
    assert len(plan.missing_genre_keys) == 2

    summary = render_dry_run_summary(plan)
    assert "Read-only discovery inventory" in summary
    assert "AMO - Genre - Unknown Genre" in summary
    assert "Synthwave" in summary
