"""Centralized, immutable configuration for local AMO execution."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

APPLE_MUSIC_URL = "https://music.apple.com/"
DEFAULT_SAMPLE_SIZE = 5
DEFAULT_NAVIGATION_TIMEOUT_MS = 30_000


@dataclass(frozen=True, slots=True)
class AppConfig:
    """Paths and safe runtime defaults for Apple Music Organizer.

    Attributes:
        project_root: Root directory containing local data, reports, and browser profile.
        apple_music_url: Official Apple Music web player URL.
        navigation_timeout_ms: Bounded Playwright navigation timeout in milliseconds.
        sample_size: Maximum number of sample rows/items captured during Phase 0 probing.
    """

    project_root: Path
    apple_music_url: str = APPLE_MUSIC_URL
    navigation_timeout_ms: int = DEFAULT_NAVIGATION_TIMEOUT_MS
    sample_size: int = DEFAULT_SAMPLE_SIZE

    @property
    def browser_profile_dir(self) -> Path:
        """Directory holding the local persistent Playwright browser profile."""
        return self.project_root / "browser_profile"

    @property
    def data_dir(self) -> Path:
        """Directory holding local extracted JSON files (gitignored)."""
        return self.project_root / "data"

    @property
    def reports_dir(self) -> Path:
        """Directory holding generated reports (gitignored)."""
        return self.project_root / "reports"

    @property
    def feasibility_report_path(self) -> Path:
        """Default output path for the Phase 0 feasibility report."""
        return self.reports_dir / "feasibility.md"


def load_config(project_root: Path | None = None) -> AppConfig:
    """Build an ``AppConfig`` anchored at ``project_root`` or the current directory."""
    resolved_root = (project_root or Path.cwd()).resolve()
    return AppConfig(project_root=resolved_root)
