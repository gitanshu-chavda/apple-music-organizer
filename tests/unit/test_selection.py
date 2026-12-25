"""Unit tests for searchable user-selected artist and genre playlists."""

from __future__ import annotations

from pathlib import Path

from apple_music_organizer.cli import main
from apple_music_organizer.playlists.preview import build_organization_plan
from apple_music_organizer.playlists.selection import (
    build_artist_and_genre_selection,
    build_selection,
    filter_organization_plan,
    list_candidates,
    preview_candidate_songs,
    resolve_selection_from_names,
    run_interactive_selection,
    run_simple_artist_selection,
    search_candidates,
)
from apple_music_organizer.processing.genre_mapping import load_genre_mapping
from apple_music_organizer.storage.json_store import (
    load_collection_export,
    load_playlist_selection,
    save_playlist_selection,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SYNTHETIC_EXPORT = PROJECT_ROOT / "fixtures" / "synthetic" / "sample_favorites.json"
GENRE_MAPPING = PROJECT_ROOT / "config" / "genre_mapping.json"


def _load_demo_plan_and_songs():
    export = load_collection_export(SYNTHETIC_EXPORT)
    mapping = load_genre_mapping(GENRE_MAPPING)
    plan = build_organization_plan(
        export.songs,
        mapping,
        source_track_count=export.stats.unique_track_count,
    )
    return plan, export.songs


def test_search_candidates_filters_artists_and_genres_case_insensitively() -> None:
    plan, _ = _load_demo_plan_and_songs()

    artists = list_candidates(plan, "artist")
    assert [c.label for c in search_candidates(artists, "  aria ")] == ["Aria Vance"]
    assert [c.label for c in search_candidates(artists, "echo")] == ["Echo & Drift"]
    assert search_candidates(artists, "nonexistent-artist") == ()

    exact_genres = list_candidates(plan, "exact_genre")
    assert [c.label for c in search_candidates(exact_genres, "rock")] == [
        "Alternative Rock",
        "Indie Rock",
    ]

    broad_genres = list_candidates(plan, "broad_genre")
    assert [c.label for c in search_candidates(broad_genres, "electro")] == ["Electronic"]


def test_filter_plan_excludes_unselected_artists_and_genres_preserving_collab_rule() -> None:
    plan, songs = _load_demo_plan_and_songs()
    songs_by_key = {song.canonical_key: song for song in songs}

    # Select ONLY Aria Vance (collaborates with Kael Nova on "Neon Skyline").
    one_artist = build_selection(selected_artists=["Aria Vance"], confirmed=True)
    filtered_one, missing_one = filter_organization_plan(plan, one_artist)

    assert [p.label for p in filtered_one.artist_groups] == ["Aria Vance"]
    assert filtered_one.exact_genre_groups == ()
    assert filtered_one.broad_genre_groups == ()
    assert missing_one == {"artist": (), "exact_genre": (), "broad_genre": ()}
    aria_songs = preview_candidate_songs(
        list_candidates(filtered_one, "artist")[0],
        songs_by_key,
    )
    assert [s.title for s in aria_songs] == ["Neon Skyline"]

    # Now select BOTH Aria Vance and Kael Nova plus one exact and one broad genre.
    multi = build_selection(
        selected_artists=["Aria Vance", "Kael Nova", "Aria Vance"],
        selected_exact_genres=["Synthwave"],
        selected_broad_genres=["Rock"],
        confirmed=True,
    )
    filtered_multi, _ = filter_organization_plan(plan, multi)
    assert [p.label for p in filtered_multi.artist_groups] == ["Aria Vance", "Kael Nova"]
    # Collaboration appears in both selected artists' playlists without duplication.
    assert filtered_multi.artist_groups[0].track_keys == ("catalog:900000101",)
    assert filtered_multi.artist_groups[1].track_keys == ("catalog:900000101",)
    assert [p.label for p in filtered_multi.exact_genre_groups] == ["Synthwave"]
    assert [p.label for p in filtered_multi.broad_genre_groups] == ["Rock"]


def test_empty_selection_never_auto_selects_any_playlist() -> None:
    plan, _ = _load_demo_plan_and_songs()
    empty = build_selection(confirmed=False)
    filtered, _ = filter_organization_plan(plan, empty)

    assert filtered.artist_groups == ()
    assert filtered.exact_genre_groups == ()
    assert filtered.broad_genre_groups == ()


def test_interactive_selector_supports_search_select_deselect_preview_and_confirm() -> None:
    plan, songs = _load_demo_plan_and_songs()
    inputs = iter(
        [
            "search aria",
            "select 1",
            "songs 1",
            "clear",
            "search kael",
            "toggle 1",
            "deselect 1",  # Verify deselecting removes Kael Nova before confirmation.
            "exact",
            "search synth",
            "select 1",
            "broad",
            "select 3",  # Rock
            "preview",
            "confirm",
            "y",
        ]
    )
    outputs: list[str] = []

    result = run_interactive_selection(
        plan,
        songs,
        input_fn=lambda _prompt: next(inputs),
        output_fn=outputs.append,
    )

    assert result is not None
    assert result.confirmed is True
    assert result.selected_artists == ("Aria Vance",)
    assert result.selected_exact_genres == ("Synthwave",)
    assert result.selected_broad_genres == ("Rock",)

    transcript = "\n".join(outputs)
    assert "Songs in AMO - Artist - Aria Vance" in transcript
    assert "Neon Skyline" in transcript
    assert "AMO - Artist - Kael Nova" not in transcript.split("Final Selection Preview")[1]


def test_interactive_selector_cancel_returns_none() -> None:
    plan, songs = _load_demo_plan_and_songs()
    inputs = iter(["select 1", "cancel"])
    outputs: list[str] = []

    result = run_interactive_selection(
        plan,
        songs,
        input_fn=lambda _prompt: next(inputs),
        output_fn=outputs.append,
    )
    assert result is None
    assert any("nothing saved" in line.lower() for line in outputs)


def test_selection_persistence_and_cli_workflow(tmp_path: Path) -> None:
    selection_path = tmp_path / "data" / "playlist_selection.json"

    # Without --confirm, CLI refuses to save.
    unconfirmed_code = main(
        [
            "--root",
            str(tmp_path),
            "select",
            "--input",
            str(SYNTHETIC_EXPORT),
            "--mapping",
            str(GENRE_MAPPING),
            "--output",
            str(selection_path),
            "--artist",
            "Aria Vance",
        ]
    )
    assert unconfirmed_code == 2
    assert not selection_path.exists()

    # With --confirm, saves only explicitly selected playlists.
    confirmed_code = main(
        [
            "--root",
            str(tmp_path),
            "select",
            "--input",
            str(SYNTHETIC_EXPORT),
            "--mapping",
            str(GENRE_MAPPING),
            "--output",
            str(selection_path),
            "--artist",
            "Aria Vance",
            "--broad-genre",
            "Rock",
            "--confirm",
        ]
    )
    assert confirmed_code == 0
    assert selection_path.exists()

    loaded = load_playlist_selection(selection_path)
    assert loaded.confirmed is True
    assert loaded.selected_artists == ("Aria Vance",)
    assert loaded.selected_broad_genres == ("Rock",)
    assert loaded.selected_exact_genres == ()

    # Preview with --selection includes ONLY selected playlists.
    preview_code = main(
        [
            "--root",
            str(tmp_path),
            "preview",
            "--input",
            str(SYNTHETIC_EXPORT),
            "--mapping",
            str(GENRE_MAPPING),
            "--selection",
            str(selection_path),
        ]
    )
    assert preview_code == 0
    summary = (tmp_path / "reports" / "dry_run_summary.md").read_text(encoding="utf-8")
    assert "Selected-only dry-run plan" in summary
    assert "AMO - Artist - Aria Vance" in summary
    assert "AMO - Broad Genre - Rock" in summary
    assert "AMO - Artist - Solenne" not in summary
    assert "AMO - Genre - Synthwave" not in summary


def test_resolve_selection_reports_missing_names_and_round_trips(tmp_path: Path) -> None:
    plan, _ = _load_demo_plan_and_songs()
    selection, missing = resolve_selection_from_names(
        plan,
        artist_names=["aria vance", "Unknown Artist"],
        exact_genre_names=["synthwave"],
        confirmed=True,
    )
    assert selection.selected_artists == ("Aria Vance",)
    assert selection.selected_exact_genres == ("Synthwave",)
    assert missing["artist"] == ("Unknown Artist",)

    target = tmp_path / "sel.json"
    save_playlist_selection(target, selection)
    assert load_playlist_selection(target) == selection


def test_simple_artist_selection_includes_selected_artists_and_all_exact_genres() -> None:
    plan, songs = _load_demo_plan_and_songs()

    # Pure helper: picking Aria Vance keeps ONLY Aria Vance for artists,
    # and includes ALL exact Apple Music genres across ALL Favourite Songs (no broad genres).
    auto = build_artist_and_genre_selection(plan, songs, ["Aria Vance"], confirmed=True)
    assert auto.selected_artists == ("Aria Vance",)
    assert auto.selected_exact_genres == (
        "Alternative Rock",
        "Dance Pop",
        "Electropop",
        "Indie Rock",
        "Synthwave",
        "Unknown Genre",
    )
    assert auto.selected_broad_genres == ()

    # Simple menu: type partial name to filter -> pick '1' -> confirm 'y'.
    inputs = iter(["aria", "1", "y"])
    outputs: list[str] = []
    chosen = run_simple_artist_selection(
        plan,
        songs,
        input_fn=lambda _prompt: next(inputs),
        output_fn=outputs.append,
    )
    assert chosen is not None
    assert chosen.selected_artists == ("Aria Vance",)
    assert "Synthwave" in chosen.selected_exact_genres
    assert "Alternative Rock" in chosen.selected_exact_genres
    assert chosen.selected_broad_genres == ()
    transcript = "\n".join(outputs)
    assert "Selected Artists + All Exact Genres" in transcript
    assert "AMO - Artist - Aria Vance" in transcript
    assert "AMO - Genre - Synthwave" in transcript
    assert "AMO - Artist - Kael Nova" not in transcript


def test_cli_artist_only_includes_all_exact_genres(tmp_path: Path) -> None:
    selection_path = tmp_path / "data" / "playlist_selection.json"
    exit_code = main(
        [
            "--root",
            str(tmp_path),
            "select",
            "--input",
            str(SYNTHETIC_EXPORT),
            "--mapping",
            str(GENRE_MAPPING),
            "--output",
            str(selection_path),
            "--artist",
            "Aria Vance",
            "--confirm",
        ]
    )
    assert exit_code == 0
    loaded = load_playlist_selection(selection_path)
    assert loaded.selected_artists == ("Aria Vance",)
    assert loaded.selected_exact_genres == (
        "Alternative Rock",
        "Dance Pop",
        "Electropop",
        "Indie Rock",
        "Synthwave",
        "Unknown Genre",
    )
    assert loaded.selected_broad_genres == ()
