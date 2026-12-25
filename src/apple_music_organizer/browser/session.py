"""Persistent visible Chromium session manager for Apple Music web player.

Safety invariants:
- Always launches Chromium in visible (headed) mode for manual sign-in.
- Never reads cookies, localStorage, sessionStorage, or network tokens.
- Keeps profile data inside a local gitignored directory.
"""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager, suppress
from typing import TYPE_CHECKING, Any

from apple_music_organizer.config import AppConfig

if TYPE_CHECKING:
    from playwright.sync_api import BrowserContext, Page


class BrowserDependencyError(RuntimeError):
    """Raised when Playwright browser dependencies are not installed."""


class BrowserSession:
    """Context manager wrapping a persistent Playwright Chromium context."""

    def __init__(self, config: AppConfig, *, headless: bool = False) -> None:
        self._config = config
        self._headless = headless

    @contextmanager
    def open_page(self, *, start_url: str | None = None) -> Generator[Page, None, None]:
        """Open a persistent Chromium context and yield the active page.

        Args:
            start_url: Optional URL to open immediately. Defaults to
                ``config.apple_music_url``. Pass ``None`` explicitly with an
                empty string to skip initial navigation.
        """
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise BrowserDependencyError(
                "Playwright is not installed. Run: pip install -e '.[browser]' "
                "and then: playwright install chromium"
            ) from exc

        profile_dir = self._config.browser_profile_dir
        profile_dir.mkdir(parents=True, exist_ok=True)

        launch_kwargs: dict[str, Any] = {
            "user_data_dir": str(profile_dir),
            "headless": self._headless,
            "viewport": {"width": 1440, "height": 900},
        }
        if self._config.browser_channel:
            launch_kwargs["channel"] = self._config.browser_channel
            # Allow installed Chrome/Edge to load Widevine CDM normally.
            launch_kwargs["ignore_default_args"] = [
                "--disable-component-update",
                "--disable-component-extensions-with-background-pages",
                "--disable-background-networking",
                "--disable-default-apps",
                "--enable-automation",
            ]

        with sync_playwright() as playwright:
            context: BrowserContext = playwright.chromium.launch_persistent_context(**launch_kwargs)
            try:
                context.set_default_timeout(self._config.navigation_timeout_ms)
                page: Page = context.pages[0] if context.pages else context.new_page()
                target_url = self._config.effective_start_url if start_url is None else start_url
                if target_url:
                    page.goto(target_url, wait_until="domcontentloaded")
                yield page
            finally:
                _safe_close(context)


def _safe_close(context: Any) -> None:
    """Close browser context gracefully if the user has not already closed it."""
    # User may close the visible window manually before hitting Enter.
    with suppress(Exception):
        context.close()
