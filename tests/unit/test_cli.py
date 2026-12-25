"""Unit tests for CLI commands and phase-gated messages."""

from __future__ import annotations

import pytest

from apple_music_organizer import __version__
from apple_music_organizer.cli import main


def test_cli_version_prints_package_version(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = main(["version"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert __version__ in captured.out


@pytest.mark.parametrize("command", ["extract", "group", "preview", "sync"])
def test_unimplemented_phase_commands_exit_nonzero_with_guidance(
    command: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    exit_code = main([command])
    captured = capsys.readouterr()

    assert exit_code == 2
    assert "not implemented yet" in captured.err


def test_connect_rejects_invalid_sample_size(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = main(["connect", "--sample-size", "0"])
    captured = capsys.readouterr()

    assert exit_code == 2
    assert "--sample-size must be >= 1" in captured.err
