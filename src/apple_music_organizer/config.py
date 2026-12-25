"""Centralized, immutable configuration for local AMO execution."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

APPLE_MUSIC_URL = "https://music.apple.com/"
DEFAULT_SAMPLE_SIZE = 5
DEFAULT_NAVIGATION_TIMEOUT_MS = 30_000
PLAYLIST_PREFIX = "AMO - "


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
    browser_channel: str | None = None
    storefront: str | None = None

    @property
    def effective_start_url(self) -> str:
        """Apple Music start URL, scoped to ``storefront`` when configured."""
        if self.storefront:
            code = self.storefront.strip().strip("/").lower()
            if code:
                return f"https://music.apple.com/{code}/"
        return self.apple_music_url

    @property
    def browser_profile_dir(self) -> Path:
        """Directory holding the local persistent Playwright browser profile."""
        if self.browser_channel:
            return self.project_root / f"browser_profile_{self.browser_channel}"
        return self.project_root / "browser_profile"

    @property
    def config_dir(self) -> Path:
        """Directory holding user-editable configuration files."""
        return self.project_root / "config"

    @property
    def genre_mapping_path(self) -> Path:
        """Editable exact-to-broad genre mapping JSON path."""
        return self.config_dir / "genre_mapping.json"

    @property
    def data_dir(self) -> Path:
        """Directory holding local extracted JSON files (gitignored)."""
        return self.project_root / "data"

    @property
    def favorites_raw_path(self) -> Path:
        """Raw read-only Favourite Songs extraction JSON."""
        return self.data_dir / "favorites.json"

    @property
    def favorites_normalized_path(self) -> Path:
        """Normalized Favourite Songs extraction JSON (post-enrichment if run)."""
        return self.data_dir / "normalized_favorites.json"

    @property
    def album_cache_path(self) -> Path:
        """Local album catalog ID -> genre metadata cache (gitignored)."""
        return self.data_dir / "album_genre_cache.json"

    @property
    def artist_groups_path(self) -> Path:
        """Grouped tracks keyed by credited artist playlist name."""
        return self.data_dir / "artist_groups.json"

    @property
    def exact_genre_groups_path(self) -> Path:
        """Grouped tracks keyed by exact genre playlist name."""
        return self.data_dir / "exact_genre_groups.json"

    @property
    def broad_genre_groups_path(self) -> Path:
        """Grouped tracks keyed by broad mapped genre playlist name."""
        return self.data_dir / "broad_genre_groups.json"

    @property
    def playlist_selection_path(self) -> Path:
        """Explicit user-selected artist and genre playlist choices (gitignored)."""
        return self.data_dir / "playlist_selection.json"

    @property
    def sync_manifest_path(self) -> Path:
        """Ownership manifest of AMO-created Apple Music playlists (gitignored)."""
        return self.data_dir / "sync_manifest.json"

    @property
    def sync_report_csv_path(self) -> Path:
        """CSV audit report produced after Phase 4 sync execution."""
        return self.reports_dir / "sync_report.csv"

    @property
    def reports_dir(self) -> Path:
        """Directory holding generated reports (gitignored)."""
        return self.project_root / "reports"

    @property
    def feasibility_report_path(self) -> Path:
        """Default output path for the Phase 0 feasibility report."""
        return self.reports_dir / "feasibility.md"

    @property
    def preview_csv_path(self) -> Path:
        """Dry-run organization preview CSV report."""
        return self.reports_dir / "organization_preview.csv"

    @property
    def preview_summary_path(self) -> Path:
        """Human-readable Markdown summary of the dry-run plan."""
        return self.reports_dir / "dry_run_summary.md"

    @property
    def unmapped_genres_csv_path(self) -> Path:
        """CSV listing exact genres without a broad mapping entry."""
        return self.reports_dir / "unmapped_genres.csv"

    @property
    def extraction_issues_csv_path(self) -> Path:
        """CSV listing weak-identity, ambiguous-artist, and missing-genre records."""
        return self.reports_dir / "extraction_issues.csv"

    @property
    def synthetic_favorites_path(self) -> Path:
        """Synthetic offline demo export committed for portfolio demonstrations."""
        return self.project_root / "fixtures" / "synthetic" / "sample_favorites.json"


def load_config(
    project_root: Path | None = None,
    *,
    browser_channel: str | None = None,
    storefront: str | None = None,
) -> AppConfig:
    """Build an ``AppConfig`` anchored at ``project_root`` or the current directory."""
    resolved_root = (project_root or Path.cwd()).resolve()
    return AppConfig(
        project_root=resolved_root,
        browser_channel=browser_channel,
        storefront=storefront,
    )
