"""Unit tests for CLI commands, offline demo/preview workflows, and disabled sync."""

from __future__ import annotations

from pathlib import Path

import pytest

from apple_music_organizer import __version__
from apple_music_organizer.cli import main
from apple_music_organizer.playlists.sync_interface import (
    DisabledPlaylistManager,
    PlaylistMutationDisabledError,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_cli_version_prints_package_version(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = main(["version"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert __version__ in captured.out


def test_disabled_playlist_manager_still_blocks_direct_writes() -> None:
    manager = DisabledPlaylistManager()
    with pytest.raises(PlaylistMutationDisabledError, match="disabled"):
        manager.create_playlist("AMO - Test")
    with pytest.raises(PlaylistMutationDisabledError, match="disabled"):
        manager.add_tracks("p.fake", ["1001"])
    with pytest.raises(PlaylistMutationDisabledError, match="disabled"):
        manager.remove_tracks("p.fake", ["1001"])


def test_sync_defaults_to_dry_run_and_rejects_missing_selection_or_remove_stale(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    synthetic_input = PROJECT_ROOT / "fixtures" / "synthetic" / "sample_favorites.json"
    mapping_file = PROJECT_ROOT / "config" / "genre_mapping.json"
    selection_path = tmp_path / "data" / "playlist_selection.json"

    # --remove-stale is Phase 5 and rejected cleanly.
    stale_code = main(["--root", str(tmp_path), "sync", "--remove-stale"])
    assert stale_code == 2
    assert "Phase 5" in capsys.readouterr().err

    # Missing selection refuses to auto-create playlists.
    missing_sel_code = main(
        [
            "--root",
            str(tmp_path),
            "sync",
            "--input",
            str(synthetic_input),
            "--mapping",
            str(mapping_file),
            "--selection",
            str(selection_path),
        ]
    )
    assert missing_sel_code == 2
    assert "never auto-creates" in capsys.readouterr().err

    # Create confirmed selection, then verify `amo sync` without --apply is dry-run only.
    assert (
        main(
            [
                "--root",
                str(tmp_path),
                "select",
                "--input",
                str(synthetic_input),
                "--mapping",
                str(mapping_file),
                "--output",
                str(selection_path),
                "--artist",
                "Aria Vance",
                "--confirm",
            ]
        )
        == 0
    )
    capsys.readouterr()

    dry_code = main(
        [
            "--root",
            str(tmp_path),
            "sync",
            "--input",
            str(synthetic_input),
            "--mapping",
            str(mapping_file),
            "--selection",
            str(selection_path),
            "--manifest",
            str(tmp_path / "data" / "sync_manifest.json"),
        ]
    )
    captured = capsys.readouterr()
    assert dry_code == 0
    assert "Dry-run only" in captured.out
    assert "AMO - Artist - Aria Vance" in captured.out
    assert "create_playlist" in captured.out


def test_connect_rejects_invalid_sample_size(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = main(["connect", "--sample-size", "0"])
    captured = capsys.readouterr()

    assert exit_code == 2
    assert "--sample-size must be >= 1" in captured.err


def test_extract_rejects_out_of_range_stable_checks(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = main(["extract", "--stable-checks", "2"])
    captured = capsys.readouterr()

    assert exit_code == 2
    assert "between 3 and 5" in captured.err


def test_demo_command_runs_offline_and_writes_outputs(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    exit_code = main(["--root", str(PROJECT_ROOT), "demo", "--output-dir", str(tmp_path)])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "AMO - Artist - Aria Vance" in captured.out
    assert "AMO - Genre - Unknown Genre" in captured.out
    assert "Disabled (read-only)" in captured.out

    assert (tmp_path / "data" / "artist_groups.json").exists()
    assert (tmp_path / "data" / "exact_genre_groups.json").exists()
    assert (tmp_path / "data" / "broad_genre_groups.json").exists()
    assert (tmp_path / "reports" / "organization_preview.csv").exists()
    assert (tmp_path / "reports" / "unmapped_genres.csv").exists()
    assert (tmp_path / "reports" / "extraction_issues.csv").exists()
    assert (tmp_path / "reports" / "dry_run_summary.md").exists()


def test_group_and_preview_commands_use_input_json(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    synthetic_input = PROJECT_ROOT / "fixtures" / "synthetic" / "sample_favorites.json"
    mapping_file = PROJECT_ROOT / "config" / "genre_mapping.json"

    group_code = main(
        [
            "--root",
            str(tmp_path),
            "group",
            "--input",
            str(synthetic_input),
            "--mapping",
            str(mapping_file),
        ]
    )
    assert group_code == 0
    assert (tmp_path / "data" / "artist_groups.json").exists()

    preview_code = main(
        [
            "--root",
            str(tmp_path),
            "preview",
            "--input",
            str(synthetic_input),
            "--mapping",
            str(mapping_file),
        ]
    )
    captured = capsys.readouterr()
    assert preview_code == 0
    assert "Dry-Run Preview" in captured.out
    assert (tmp_path / "reports" / "organization_preview.csv").exists()
