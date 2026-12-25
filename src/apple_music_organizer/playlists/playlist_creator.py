"""Manifest-gated Apple Music playlist creation and track addition (Phase 4).

Safety invariants:
- Default mode is dry-run (``build_sync_plan`` / ``render_sync_plan``).
- Never modifies ``Favourite Songs`` or any playlist not positively owned via
  stable ``playlist_id`` in ``data/sync_manifest.json``.
- Never overwrites a pre-existing playlist with a conflicting name.
- Verifies full UI mode (``Play`` button present, not ``Preview``) before writing.
- Records each created/updated playlist atomically in the manifest immediately.
- Skips tracks lacking catalog song IDs (flagged ``weak_identity``) instead of guessing.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Mapping, Set
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from apple_music_organizer.models.groups import OrganizationPlan, PlaylistCategory
from apple_music_organizer.models.song import Song
from apple_music_organizer.processing.normalize import normalize_key
from apple_music_organizer.storage.json_store import write_csv_atomic
from apple_music_organizer.storage.manifest import (
    ManifestPlaylist,
    SyncManifest,
    find_owned_playlist_by_name,
    record_playlist_state,
    save_sync_manifest,
    verify_playlist_ownership,
)

SyncActionKind = Literal[
    "create_playlist",
    "add_tracks",
    "skip_up_to_date",
    "skip_conflict_unowned",
    "skip_no_catalog_tracks",
]

_PLAYLIST_ID_RE = re.compile(r"/library/playlist/(?P<pid>p\.[A-Za-z0-9]+)")
_SONG_ID_RE = re.compile(r"/song/(?:[^/]+/)?(?P<sid>\d+)")

# Verified Phase 0 Chrome /in/ UI selectors.
PLAYLIST_DIALOG_SELECTOR = 'dialog[data-testid="dialog"]'
PLAYLIST_TITLE_INPUT_SELECTOR = 'input[data-testid="playlist-title-input"]'
PLAYLIST_CREATE_BUTTON_SELECTOR = 'dialog[data-testid="dialog"] button:has-text("Create")'
TRACK_ROW_SELECTOR = '[data-testid="track-list-item"]'


class PlaylistSyncError(RuntimeError):
    """Raised when live playlist creation/sync cannot proceed safely."""


@dataclass(frozen=True, slots=True)
class SyncAction:
    """Planned mutation or safe skip for a single user-selected playlist."""

    playlist_name: str
    category: PlaylistCategory
    action: SyncActionKind
    playlist_id: str | None
    track_ids_to_add: tuple[str, ...]
    skipped_weak_track_keys: tuple[str, ...]
    reason: str


@dataclass(frozen=True, slots=True)
class SyncPlan:
    """Idempotent Phase 4 sync plan computed from selected proposals and manifest."""

    generated_at_utc: str
    actions: tuple[SyncAction, ...]

    @property
    def mutating_actions(self) -> tuple[SyncAction, ...]:
        return tuple(a for a in self.actions if a.action in {"create_playlist", "add_tracks"})

    @property
    def total_tracks_to_add(self) -> int:
        return sum(len(a.track_ids_to_add) for a in self.mutating_actions)


@dataclass(frozen=True, slots=True)
class SyncActionResult:
    """Observed outcome recorded after attempting a single ``SyncAction``."""

    playlist_name: str
    action: SyncActionKind
    status: Literal["success", "skipped", "partial", "failed"]
    playlist_id: str | None
    added_count: int
    failed_track_ids: tuple[str, ...]
    verified_row_count: int | None
    message: str


def build_sync_plan(
    plan: OrganizationPlan,
    songs_by_key: Mapping[str, Song],
    manifest: SyncManifest,
    *,
    existing_ui_names: Set[str] = frozenset(),
) -> SyncPlan:
    """Compute a safe, idempotent ``SyncPlan`` (pure function, zero browser calls)."""
    normalized_existing = {normalize_key(name) for name in existing_ui_names}
    actions: list[SyncAction] = []

    for proposal in (*plan.artist_groups, *plan.exact_genre_groups, *plan.broad_genre_groups):
        desired_ids: list[str] = []
        seen_ids: set[str] = set()
        weak_keys: list[str] = []

        for key in proposal.track_keys:
            song = songs_by_key.get(key)
            if song is None or not song.track_id:
                weak_keys.append(key)
                continue
            if song.track_id in seen_ids:
                continue
            seen_ids.add(song.track_id)
            desired_ids.append(song.track_id)

        if not desired_ids:
            actions.append(
                SyncAction(
                    playlist_name=proposal.name,
                    category=proposal.category,
                    action="skip_no_catalog_tracks",
                    playlist_id=None,
                    track_ids_to_add=(),
                    skipped_weak_track_keys=tuple(weak_keys),
                    reason="No catalog-ID tracks available to add safely.",
                )
            )
            continue

        owned = find_owned_playlist_by_name(manifest, proposal.name)
        if owned is not None:
            if not verify_playlist_ownership(
                manifest,
                playlist_id=owned.playlist_id,
                expected_name=proposal.name,
            ):
                actions.append(
                    SyncAction(
                        playlist_name=proposal.name,
                        category=proposal.category,
                        action="skip_conflict_unowned",
                        playlist_id=owned.playlist_id,
                        track_ids_to_add=(),
                        skipped_weak_track_keys=tuple(weak_keys),
                        reason="Manifest ownership check failed; refusing to modify.",
                    )
                )
                continue

            existing_ids = set(owned.verified_track_ids)
            missing_ids = tuple(tid for tid in desired_ids if tid not in existing_ids)
            if not missing_ids:
                actions.append(
                    SyncAction(
                        playlist_name=proposal.name,
                        category=proposal.category,
                        action="skip_up_to_date",
                        playlist_id=owned.playlist_id,
                        track_ids_to_add=(),
                        skipped_weak_track_keys=tuple(weak_keys),
                        reason="All catalog-ID tracks already verified in AMO-owned playlist.",
                    )
                )
            else:
                actions.append(
                    SyncAction(
                        playlist_name=proposal.name,
                        category=proposal.category,
                        action="add_tracks",
                        playlist_id=owned.playlist_id,
                        track_ids_to_add=missing_ids,
                        skipped_weak_track_keys=tuple(weak_keys),
                        reason=f"Add {len(missing_ids)} missing track(s) to AMO-owned playlist.",
                    )
                )
            continue

        # Not recorded as owned in manifest: NEVER overwrite a pre-existing playlist!
        if normalize_key(proposal.name) in normalized_existing:
            actions.append(
                SyncAction(
                    playlist_name=proposal.name,
                    category=proposal.category,
                    action="skip_conflict_unowned",
                    playlist_id=None,
                    track_ids_to_add=(),
                    skipped_weak_track_keys=tuple(weak_keys),
                    reason=(
                        "A playlist with this name already exists in Apple Music and is not "
                        "recorded as AMO-owned in data/sync_manifest.json."
                    ),
                )
            )
            continue

        actions.append(
            SyncAction(
                playlist_name=proposal.name,
                category=proposal.category,
                action="create_playlist",
                playlist_id=None,
                track_ids_to_add=tuple(desired_ids),
                skipped_weak_track_keys=tuple(weak_keys),
                reason=f"Create new AMO-owned playlist with {len(desired_ids)} track(s).",
            )
        )

    return SyncPlan(
        generated_at_utc=datetime.now(UTC).isoformat(timespec="seconds"),
        actions=tuple(actions),
    )


def render_sync_plan(sync_plan: SyncPlan) -> str:
    """Format a human-readable Phase 4 sync plan summary."""
    create_count = sum(1 for a in sync_plan.actions if a.action == "create_playlist")
    update_count = sum(1 for a in sync_plan.actions if a.action == "add_tracks")
    up_to_date = sum(1 for a in sync_plan.actions if a.action == "skip_up_to_date")
    conflicts = sum(1 for a in sync_plan.actions if a.action == "skip_conflict_unowned")
    no_catalog = sum(1 for a in sync_plan.actions if a.action == "skip_no_catalog_tracks")

    lines = [
        "# Apple Music Organizer — Phase 4 Sync Plan",
        "",
        f"- **Generated (UTC):** `{sync_plan.generated_at_utc}`",
        f"- **Playlists to create:** {create_count}",
        f"- **Owned playlists to update (add missing tracks):** {update_count}",
        f"- **Total tracks to add:** {sync_plan.total_tracks_to_add}",
        f"- **Already up to date:** {up_to_date}",
        f"- **Skipped (unowned name conflict):** {conflicts}",
        f"- **Skipped (no catalog-ID tracks):** {no_catalog}",
        "",
        "| Action | Playlist | Tracks | Weak IDs Skipped | Note |",
        "|---|---|---:|---:|---|",
    ]
    for action in sync_plan.actions:
        lines.append(
            f"| `{action.action}` | `{action.playlist_name}` | "
            f"{len(action.track_ids_to_add)} | {len(action.skipped_weak_track_keys)} | "
            f"{action.reason} |"
        )
    lines.append("")
    return "\n".join(lines)


def write_sync_report_csv(path: Path, results: list[SyncActionResult]) -> Path:
    """Persist Phase 4 execution outcomes atomically to ``reports/sync_report.csv``."""
    return write_csv_atomic(
        path,
        (
            "playlist_name",
            "action",
            "status",
            "playlist_id",
            "added_count",
            "failed_track_ids",
            "verified_row_count",
            "message",
        ),
        (
            (
                r.playlist_name,
                r.action,
                r.status,
                r.playlist_id or "",
                r.added_count,
                "; ".join(r.failed_track_ids),
                "" if r.verified_row_count is None else r.verified_row_count,
                r.message,
            )
            for r in results
        ),
    )


def list_sidebar_playlist_names(page: Any) -> set[str]:
    """Read visible sidebar playlist names (used to prevent unowned name conflicts)."""
    names: list[str] = page.evaluate(
        """() => Array.from(document.querySelectorAll('nav a[href*="/library/playlist/"]'))
          .map((a) => (a.innerText || a.textContent || '').trim())
          .filter(Boolean)"""
    )
    return set(names)


def verify_full_write_mode(page: Any) -> None:
    """Abort if the session is still in read-only ``Preview`` mode."""
    play_visible = page.locator("main button:has-text('Play')").first.count() > 0
    if not play_visible:
        raise PlaylistSyncError(
            "Apple Music Web Player is not showing the 'Play' button (likely preview/wrong "
            "storefront mode). Launch with '--browser chrome --storefront <code>' and confirm "
            "you are signed in to your subscribed storefront."
        )


def apply_sync_plan(
    page: Any,
    sync_plan: SyncPlan,
    manifest: SyncManifest,
    *,
    manifest_path: Path,
    favourites_url: str,
    delay_ms: int = 700,
    max_retries: int = 2,
    progress_callback: Callable[[str], None] | None = None,
) -> tuple[SyncManifest, list[SyncActionResult]]:
    """Execute ``create_playlist`` and ``add_tracks`` actions safely via visible Chrome UI.

    Persists ``data/sync_manifest.json`` atomically after each created/verified playlist.
    """
    verify_full_write_mode(page)
    results: list[SyncActionResult] = []
    current_manifest = manifest
    sidebar_names = list_sidebar_playlist_names(page)

    for action in sync_plan.actions:
        if action.action in {"skip_up_to_date", "skip_conflict_unowned", "skip_no_catalog_tracks"}:
            results.append(
                SyncActionResult(
                    playlist_name=action.playlist_name,
                    action=action.action,
                    status="skipped",
                    playlist_id=action.playlist_id,
                    added_count=0,
                    failed_track_ids=(),
                    verified_row_count=None,
                    message=action.reason,
                )
            )
            continue

        # Re-check conflict safety immediately before creating.
        if action.action == "create_playlist" and any(
            normalize_key(name) == normalize_key(action.playlist_name) for name in sidebar_names
        ):
            results.append(
                SyncActionResult(
                    playlist_name=action.playlist_name,
                    action="skip_conflict_unowned",
                    status="skipped",
                    playlist_id=None,
                    added_count=0,
                    failed_track_ids=(),
                    verified_row_count=None,
                    message="Conflict detected in sidebar immediately before create; skipped.",
                )
            )
            continue

        # Ensure we are on Favourite Songs before selecting track rows.
        fav_id_match = _PLAYLIST_ID_RE.search(favourites_url)
        fav_pid = fav_id_match.group("pid") if fav_id_match else ""
        on_favourites = fav_pid in str(page.url) if fav_pid else favourites_url in str(page.url)
        if not on_favourites:
            page.goto(favourites_url, wait_until="domcontentloaded", timeout=30_000)
            _wait_for_tracklist(page, timeout_s=20.0)
            loaded = _preload_all_track_rows(page)
            if progress_callback:
                progress_callback(f"Preloaded {loaded} track row(s) from Favourite Songs.")
        elif page.locator(TRACK_ROW_SELECTOR).count() <= 100:
            loaded = _preload_all_track_rows(page)
            if progress_callback:
                progress_callback(f"Preloaded {loaded} track row(s) from Favourite Songs.")

        playlist_id = action.playlist_id
        playlist_url = ""
        added_ids: list[str] = []
        failed_ids: list[str] = []
        remaining_ids = list(action.track_ids_to_add)

        if action.action == "create_playlist":
            first_tid = remaining_ids[0]
            try:
                playlist_id, playlist_url = _create_playlist_from_track(
                    page,
                    track_id=first_tid,
                    playlist_name=action.playlist_name,
                    delay_ms=delay_ms,
                )
                added_ids.append(first_tid)
                remaining_ids = remaining_ids[1:]
                sidebar_names.add(action.playlist_name)

                # Immediately record ownership in manifest so crashes never lose ownership!
                entry = ManifestPlaylist(
                    playlist_id=playlist_id,
                    name=action.playlist_name,
                    url=playlist_url,
                    created_by="amo-phase4",
                    owned=True,
                    verified_track_ids=tuple(added_ids),
                    verified_row_count=len(added_ids),
                    last_synced_utc=datetime.now(UTC).isoformat(timespec="seconds"),
                )
                current_manifest = record_playlist_state(current_manifest, entry)
                save_sync_manifest(manifest_path, current_manifest)
                if progress_callback:
                    progress_callback(f"Created {action.playlist_name} ({playlist_id})")

                # Reload once before adding songs 2..N: Apple Music's Add to Playlist
                # submenu caches the pre-create playlist list until a fresh page load.
                if remaining_ids:
                    if progress_callback:
                        progress_callback(
                            f"Reloading Favourite Songs so '{action.playlist_name}' "
                            "appears in Add to Playlist submenu..."
                        )
                    page.goto(favourites_url, wait_until="domcontentloaded", timeout=30_000)
                    _wait_for_tracklist(page, timeout_s=20.0)
                    loaded = _preload_all_track_rows(page)
                    if progress_callback:
                        progress_callback(f"Preloaded {loaded} track row(s) from Favourite Songs.")
            except Exception as exc:
                results.append(
                    SyncActionResult(
                        playlist_name=action.playlist_name,
                        action=action.action,
                        status="failed",
                        playlist_id=None,
                        added_count=0,
                        failed_track_ids=action.track_ids_to_add,
                        verified_row_count=None,
                        message=f"Create failed: {type(exc).__name__}: {exc}",
                    )
                )
                continue
        else:
            if not playlist_id or not verify_playlist_ownership(
                current_manifest,
                playlist_id=playlist_id,
                expected_name=action.playlist_name,
            ):
                results.append(
                    SyncActionResult(
                        playlist_name=action.playlist_name,
                        action="skip_conflict_unowned",
                        status="skipped",
                        playlist_id=playlist_id,
                        added_count=0,
                        failed_track_ids=(),
                        verified_row_count=None,
                        message="Ownership check failed before add_tracks; skipped.",
                    )
                )
                continue
            playlist_url = current_manifest.playlists[playlist_id].url

        # Ensure all lazy-loaded rows are mounted before adding remaining tracks
        # (creating a playlist may reload Favourite Songs back to only 100 rows).
        if remaining_ids and page.locator(TRACK_ROW_SELECTOR).count() < 200:
            _preload_all_track_rows(page)

        # Add remaining tracks with bounded retries and per-track manifest checkpoints.
        did_fallback_preload = False
        for tid in remaining_ids:
            ok = False
            last_error = ""
            for attempt in range(max_retries):
                try:
                    _add_track_to_existing_playlist(
                        page,
                        track_id=tid,
                        playlist_name=action.playlist_name,
                        delay_ms=delay_ms,
                    )
                    ok = True
                    break
                except Exception as exc:
                    last_error = f"{type(exc).__name__}: {str(exc).splitlines()[0][:140]}"
                    with suppress(Exception):
                        page.keyboard.press("Escape")
                    # Re-preload once per playlist if a track wasn't mounted yet.
                    if (
                        attempt == 0
                        and not did_fallback_preload
                        and isinstance(exc, PlaylistSyncError)
                        and "not mounted" in str(exc)
                    ):
                        did_fallback_preload = True
                        with suppress(Exception):
                            _preload_all_track_rows(page)
                    page.wait_for_timeout(500)
            if ok:
                added_ids.append(tid)
                # Checkpoint immediately so Ctrl+C mid-playlist never loses added track IDs.
                existing_verified = current_manifest.playlists[playlist_id].verified_track_ids
                merged_ids = tuple(dict.fromkeys((*existing_verified, *added_ids)))
                cp_entry = ManifestPlaylist(
                    playlist_id=playlist_id,
                    name=action.playlist_name,
                    url=playlist_url,
                    created_by=current_manifest.playlists[playlist_id].created_by,
                    owned=True,
                    verified_track_ids=merged_ids,
                    verified_row_count=len(merged_ids),
                    last_synced_utc=datetime.now(UTC).isoformat(timespec="seconds"),
                )
                current_manifest = record_playlist_state(current_manifest, cp_entry)
                save_sync_manifest(manifest_path, current_manifest)
                if progress_callback:
                    progress_callback(f"  + {tid} -> {action.playlist_name}")
            else:
                failed_ids.append(tid)
                if progress_callback:
                    progress_callback(f"  ! failed {tid} -> {action.playlist_name} ({last_error})")

        # Verify actual playlist membership by opening the playlist page.
        verified_ids: tuple[str, ...] = ()
        verified_count: int | None = None
        if playlist_url:
            try:
                verified_ids, verified_count = _verify_playlist_contents(page, playlist_url)
            except Exception:
                verified_ids = tuple(
                    dict.fromkeys(
                        (
                            *current_manifest.playlists[playlist_id].verified_track_ids,
                            *added_ids,
                        )
                    )
                )
                verified_count = None

        entry = ManifestPlaylist(
            playlist_id=playlist_id,
            name=action.playlist_name,
            url=playlist_url,
            created_by=current_manifest.playlists[playlist_id].created_by,
            owned=True,
            verified_track_ids=verified_ids,
            verified_row_count=(
                verified_count if verified_count is not None else len(verified_ids)
            ),
            last_synced_utc=datetime.now(UTC).isoformat(timespec="seconds"),
        )
        current_manifest = record_playlist_state(current_manifest, entry)
        save_sync_manifest(manifest_path, current_manifest)

        status: Literal["success", "partial", "failed"]
        if not failed_ids:
            status = "success"
        elif added_ids:
            status = "partial"
        else:
            status = "failed"

        results.append(
            SyncActionResult(
                playlist_name=action.playlist_name,
                action=action.action,
                status=status,
                playlist_id=playlist_id,
                added_count=len(added_ids),
                failed_track_ids=tuple(failed_ids),
                verified_row_count=verified_count,
                message=(
                    f"Added {len(added_ids)} track(s); verified rows={verified_count}."
                    if not failed_ids
                    else f"Added {len(added_ids)}, failed {len(failed_ids)}."
                ),
            )
        )

    return current_manifest, results


def _wait_for_tracklist(page: Any, *, timeout_s: float = 20.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if page.locator(TRACK_ROW_SELECTOR).count() > 0:
            page.wait_for_timeout(1000)
            return
        time.sleep(0.5)
    raise PlaylistSyncError("Tracklist rows did not load in time.")


def _preload_all_track_rows(page: Any, *, max_steps: int = 120) -> int:
    """Scroll Favourite Songs once so lazy-loaded rows remain mounted in DOM."""
    sc_sel = 'div#scrollable-page[data-testid="main-section"]'
    has_scroller = bool(page.evaluate("(sel) => !!document.querySelector(sel)", sc_sel))
    if not has_scroller:
        return int(page.locator(TRACK_ROW_SELECTOR).count())

    stable_bottom = 0
    last_count = 0
    last_height = 0
    for _ in range(max_steps):
        metrics: dict[str, int] | None = page.evaluate(
            """(sel) => {
              const el = document.querySelector(sel);
              if (!el) return null;
              return {
                scrollTop: Math.round(el.scrollTop),
                clientHeight: Math.round(el.clientHeight),
                scrollHeight: Math.round(el.scrollHeight),
              };
            }""",
            sc_sel,
        )
        if metrics is None:
            break
        count = int(page.locator(TRACK_ROW_SELECTOR).count())
        at_bottom = metrics["scrollTop"] + metrics["clientHeight"] >= metrics["scrollHeight"] - 10
        grew = count > last_count or metrics["scrollHeight"] > last_height + 5
        last_count = max(last_count, count)
        last_height = max(last_height, metrics["scrollHeight"])

        if at_bottom and not grew:
            stable_bottom += 1
            if stable_bottom >= 5:
                break
        else:
            stable_bottom = 0

        page.evaluate(
            """(sel) => {
              const el = document.querySelector(sel);
              if (!el) return;
              const delta = Math.round(el.clientHeight * 0.8);
              el.scrollTop = Math.min(el.scrollHeight, el.scrollTop + delta);
              el.dispatchEvent(new Event("scroll"));
            }""",
            sc_sel,
        )
        page.wait_for_timeout(1600)

    # Return to top politely so row-0 hovers start cleanly.
    page.evaluate(
        "(sel) => { const el = document.querySelector(sel); if (el) el.scrollTop = 0; }",
        sc_sel,
    )
    page.wait_for_timeout(300)
    return last_count


def _locate_track_row_by_id(page: Any, track_id: str) -> Any:
    selector = f'{TRACK_ROW_SELECTOR}:has(a[href*="/song/"][href*="/{track_id}"])'
    row = page.locator(selector).first
    if row.count() > 0:
        return row
    raise PlaylistSyncError(f"Track ID {track_id} is not mounted in Favourite Songs DOM.")


def _create_playlist_from_track(
    page: Any,
    *,
    track_id: str,
    playlist_name: str,
    delay_ms: int,
) -> tuple[str, str]:
    row = _locate_track_row_by_id(page, track_id)
    row.scroll_into_view_if_needed(timeout=5_000)
    row.hover(timeout=5_000)
    page.wait_for_timeout(300)
    row.locator("button[aria-label='more']").first.click(timeout=5_000)
    page.wait_for_timeout(delay_ms)

    page.locator("[role='menu'] button").filter(has_text="Add to Playlist").first.hover(
        timeout=5_000
    )
    page.wait_for_timeout(delay_ms)
    page.locator("[role='menu'] button").filter(has_text="New Playlist").first.click(timeout=5_000)
    page.wait_for_timeout(delay_ms)

    name_input = page.locator(PLAYLIST_TITLE_INPUT_SELECTOR).first
    name_input.wait_for(state="visible", timeout=8_000)
    name_input.fill(playlist_name, timeout=5_000)
    page.wait_for_timeout(300)
    page.locator(PLAYLIST_CREATE_BUTTON_SELECTOR).first.click(timeout=5_000)
    page.wait_for_timeout(2500)

    link = _find_exact_sidebar_playlist_link(page, playlist_name)
    if link is None:
        page.reload(wait_until="domcontentloaded", timeout=30_000)
        _wait_for_tracklist(page, timeout_s=20.0)
        link = _find_exact_sidebar_playlist_link(page, playlist_name)
    if link is None:
        raise PlaylistSyncError(f"Could not find newly created playlist link for {playlist_name!r}")

    raw_href = link.get("href", "")
    url = raw_href if raw_href.startswith("http") else f"https://music.apple.com{raw_href}"
    match = _PLAYLIST_ID_RE.search(url)
    if not match:
        raise PlaylistSyncError(f"Could not parse stable playlist ID from URL: {url!r}")
    return match.group("pid"), url


def _find_exact_sidebar_playlist_link(page: Any, playlist_name: str) -> dict[str, str] | None:
    """Find an exact-name sidebar playlist link without selector-escaping hazards."""
    result: dict[str, str] | None = page.evaluate(
        """(targetName) => {
          const links = Array.from(document.querySelectorAll('nav a[href*="/library/playlist/"]'));
          for (const a of links) {
            const text = (a.innerText || a.textContent || '').trim();
            if (text === targetName) {
              return { text, href: a.getAttribute('href') || '' };
            }
          }
          return null;
        }""",
        playlist_name,
    )
    return result


def _add_track_to_existing_playlist(
    page: Any,
    *,
    track_id: str,
    playlist_name: str,
    delay_ms: int,
) -> None:
    row = _locate_track_row_by_id(page, track_id)
    row.scroll_into_view_if_needed(timeout=5_000)
    row.hover(timeout=5_000)
    page.wait_for_timeout(250)
    row.locator("button[aria-label='more']").first.click(timeout=5_000)
    page.wait_for_timeout(delay_ms)

    add_trigger = page.locator("[role='menu'] button").filter(has_text="Add to Playlist").first
    add_trigger.hover(timeout=5_000)
    page.wait_for_timeout(delay_ms)

    # Target the exact button inside the innermost visible submenu (handles special chars
    # like apostrophes and avoids ambiguous LI/SPAN/Recents duplicates).
    clicked = bool(
        page.evaluate(
            """(targetName) => {
              const menus = Array.from(document.querySelectorAll('[role="menu"]'))
                .filter((m) => m.getBoundingClientRect().width > 0);
              if (menus.length === 0) return false;
              const sub = menus[menus.length - 1];
              const buttons = Array.from(sub.querySelectorAll('button'));
              const match = buttons.find((b) => (b.innerText || '').trim() === targetName);
              if (!match) return false;
              match.scrollIntoView({ block: 'nearest' });
              match.click();
              return true;
            }""",
            playlist_name,
        )
    )
    if not clicked:
        raise PlaylistSyncError(
            f"Playlist button {playlist_name!r} not found in Add to Playlist submenu."
        )
    page.wait_for_timeout(delay_ms)


def _verify_playlist_contents(page: Any, playlist_url: str) -> tuple[tuple[str, ...], int]:
    page.goto(playlist_url, wait_until="domcontentloaded", timeout=30_000)
    _wait_for_tracklist(page, timeout_s=20.0)
    if page.locator(TRACK_ROW_SELECTOR).count() >= 100:
        _preload_all_track_rows(page)
    paths: list[str] = page.evaluate(
        """(sel) => Array.from(document.querySelectorAll(sel)).map((r) => {
          const a = r.querySelector('a[href*="/song/"]');
          return a ? new URL(a.href).pathname : '';
        })""",
        TRACK_ROW_SELECTOR,
    )
    ids: list[str] = []
    for path in paths:
        match = _SONG_ID_RE.search(path)
        if match:
            ids.append(match.group("sid"))
    return tuple(dict.fromkeys(ids)), len(paths)
