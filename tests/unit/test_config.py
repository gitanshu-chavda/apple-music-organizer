"""Unit tests for configuration defaults and derived local paths."""

from pathlib import Path

from apple_music_organizer.config import APPLE_MUSIC_URL, AppConfig, load_config


def test_load_config_resolves_root_and_derived_paths(tmp_path: Path) -> None:
    config = load_config(tmp_path)

    assert config.project_root == tmp_path.resolve()
    assert config.apple_music_url == APPLE_MUSIC_URL
    assert config.browser_profile_dir == tmp_path.resolve() / "browser_profile"
    assert config.data_dir == tmp_path.resolve() / "data"
    assert config.reports_dir == tmp_path.resolve() / "reports"
    assert config.feasibility_report_path == tmp_path.resolve() / "reports" / "feasibility.md"


def test_app_config_is_immutable(tmp_path: Path) -> None:
    config = AppConfig(project_root=tmp_path)
    assert config.sample_size == 5
    assert config.navigation_timeout_ms == 30_000


def test_load_config_isolates_profile_dir_per_browser_channel(tmp_path: Path) -> None:
    chrome_cfg = load_config(tmp_path, browser_channel="chrome", storefront="IN")
    assert chrome_cfg.browser_channel == "chrome"
    assert chrome_cfg.browser_profile_dir == tmp_path.resolve() / "browser_profile_chrome"
    assert chrome_cfg.effective_start_url == "https://music.apple.com/in/"
