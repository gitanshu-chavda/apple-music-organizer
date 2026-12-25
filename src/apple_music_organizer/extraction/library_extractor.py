"""Read-only Apple Music Favourite Songs extraction with incremental scrolling.

Safety invariants:
- Strictly inspects visible rendered DOM elements.
- Never reads cookies, localStorage, sessionStorage, tokens, or private endpoints.
- Verifies the visible source heading is ``Favourite Songs`` before extracting.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from apple_music_organizer.extraction.selectors import (
    SCROLL_CONTAINER_SELECTOR,
    TRACK_ALBUM_TEXT_SELECTOR,
    TRACK_ARTIST_TEXT_SELECTOR,
    TRACK_DURATION_SELECTOR,
    TRACK_ROW_SELECTOR,
    TRACK_TITLE_SELECTOR,
)
from apple_music_organizer.models.song import (
    SCHEMA_VERSION,
    ArtistCredit,
    CollectionExport,
    ExtractionStats,
    IdentityKind,
    Song,
)
from apple_music_organizer.processing.normalize import normalize_key, normalize_text

FAVOURITE_SONGS_LABEL = "Favourite Songs"
NO_TOTAL_COUNT_LIMITATION = (
    "Apple Music web player does not display a total song count on Favourite Songs "
    "for independent completeness verification."
)

_CATALOG_ID_RE = re.compile(r"/(?P<kind>song|artist|album)/(?:[^/]+/)?(?P<id>\d+)(?:/|$)")
_DURATION_RE = re.compile(r"^(?:(?P<hours>\d+):)?(?P<minutes>\d{1,2}):(?P<seconds>\d{2})$")

_SNAPSHOT_ROWS_SCRIPT = """
({ rowSelector, titleSelector, artistSelector, albumSelector, durationSelector }) => {
  const safePath = (rawHref) => {
    try {
      const parsed = new URL(rawHref, window.location.href);
      if (parsed.protocol === "http:" || parsed.protocol === "https:") {
        return { origin: parsed.origin, pathname: parsed.pathname };
      }
      return { origin: "", pathname: parsed.pathname };
    } catch {
      return { origin: "", pathname: "" };
    }
  };

  const textOf = (root, selector) => {
    const el = root.querySelector(selector);
    return el ? (el.innerText || el.textContent || "").trim().replace(/\\s+/g, " ") : "";
  };

  const rows = Array.from(document.querySelectorAll(rowSelector));
  return rows.map((row) => {
    const anchors = Array.from(row.querySelectorAll("a[href]")).map((a) => {
      const info = safePath(a.getAttribute("href") || "");
      return {
        text: (a.innerText || a.textContent || "").trim().replace(/\\s+/g, " "),
        origin: info.origin,
        path: info.pathname,
      };
    });
    return {
      title: textOf(row, titleSelector),
      artist_display: textOf(row, artistSelector),
      album: textOf(row, albumSelector),
      duration_text: textOf(row, durationSelector),
      song_links: anchors.filter((a) => a.path.includes("/song/")),
      artist_links: anchors.filter((a) => a.path.includes("/artist/")),
      album_links: anchors.filter((a) => a.path.includes("/album/")),
    };
  });
}
"""


class SourceVerificationError(RuntimeError):
    """Raised when the open page is not positively verified as Favourite Songs."""


class ExtractionError(RuntimeError):
    """Raised when collection extraction cannot locate required visible UI structure."""


def extract_catalog_id(path: str | None, expected_kind: str) -> str | None:
    """Extract a numeric Apple Music catalog ID from a URL path if present."""
    if not path:
        return None
    match = _CATALOG_ID_RE.search(path)
    if not match or match.group("kind") != expected_kind:
        return None
    return match.group("id")


def parse_duration_ms(duration_text: str | None) -> int | None:
    """Convert ``MM:SS`` or ``H:MM:SS`` text into milliseconds, or ``None``."""
    if not duration_text:
        return None
    match = _DURATION_RE.match(normalize_text(duration_text))
    if not match:
        return None
    hours = int(match.group("hours") or 0)
    minutes = int(match.group("minutes"))
    seconds = int(match.group("seconds"))
    if seconds >= 60:
        return None
    total_seconds = hours * 3600 + minutes * 60 + seconds
    return total_seconds * 1000


def build_composite_key(
    title: str,
    artist_display: str,
    album: str | None,
    duration_text: str | None,
) -> str:
    """Build a conservative composite identity key for tracks without catalog IDs."""
    parts = [
        normalize_key(title),
        normalize_key(artist_display),
        normalize_key(album or ""),
        normalize_key(duration_text or ""),
    ]
    return "|".join(parts)


def _clean_catalog_url(origin: str, path: str) -> str | None:
    if not path:
        return None
    if origin:
        parsed = urlsplit(f"{origin}{path}")
        if parsed.scheme in {"http", "https"}:
            return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))
    return path


def deduplicate_artists(raw_artist_links: Sequence[dict[str, str]]) -> list[ArtistCredit]:
    """Extract structured credited artists and deduplicate repeated anchors.

    Deduplication order: numeric ``artist_id`` -> URL path -> normalized name.
    Never splits artist names heuristically on commas, ampersands, or ``feat.``.
    """
    seen: set[str] = set()
    credits: list[ArtistCredit] = []

    for link in raw_artist_links:
        name = normalize_text(str(link.get("text", "")))
        path = str(link.get("path", "")).strip()
        origin = str(link.get("origin", "")).strip()
        if not name:
            continue

        artist_id = extract_catalog_id(path, "artist")
        url = _clean_catalog_url(origin, path) if path else None
        dedup_key = (
            f"id:{artist_id}"
            if artist_id
            else f"path:{path.casefold()}"
            if path
            else f"name:{normalize_key(name)}"
        )
        if dedup_key in seen:
            continue
        seen.add(dedup_key)
        credits.append(ArtistCredit(name=name, artist_id=artist_id, url=url))

    return credits


def build_song_from_raw_row(
    raw_row: dict[str, Any],
    *,
    source_collection: str = FAVOURITE_SONGS_LABEL,
    source_url: str | None = None,
) -> Song:
    """Convert a scraped visible DOM row dictionary into a typed ``Song``."""
    title = normalize_text(str(raw_row.get("title", "")))
    artist_display = normalize_text(str(raw_row.get("artist_display", "")))
    album_raw = normalize_text(str(raw_row.get("album", "")))
    album = album_raw or None
    duration_raw = normalize_text(str(raw_row.get("duration_text", "")))
    duration_text = duration_raw or None
    duration_ms = parse_duration_ms(duration_text)

    song_links = list(raw_row.get("song_links", ()))
    artist_links = list(raw_row.get("artist_links", ()))
    album_links = list(raw_row.get("album_links", ()))

    track_id: str | None = None
    song_url: str | None = None
    if song_links:
        first_song = song_links[0]
        s_path = str(first_song.get("path", "")).strip()
        s_origin = str(first_song.get("origin", "")).strip()
        track_id = extract_catalog_id(s_path, "song")
        song_url = _clean_catalog_url(s_origin, s_path)

    album_id: str | None = None
    album_url: str | None = None
    if album_links:
        first_album = album_links[0]
        a_path = str(first_album.get("path", "")).strip()
        a_origin = str(first_album.get("origin", "")).strip()
        album_id = extract_catalog_id(a_path, "album")
        album_url = _clean_catalog_url(a_origin, a_path)

    warnings: list[str] = []

    identity_kind: IdentityKind
    if track_id:
        identity_kind = "catalog_id"
    else:
        identity_kind = "weak_identity"
        warnings.append("weak_identity")

    structured_artists = deduplicate_artists(artist_links)
    if structured_artists:
        artists = tuple(structured_artists)
        artist_display = ", ".join(credit.name for credit in artists)
    else:
        # Never split combined artist strings heuristically; preserve as single credit and flag.
        artists = (ArtistCredit(name=artist_display),) if artist_display else ()
        warnings.append("ambiguous_artists")

    if not album_url:
        warnings.append("missing_album_link")

    warnings.append("missing_genre")

    composite_key = build_composite_key(title, artist_display, album, duration_text)

    return Song(
        track_id=track_id,
        composite_key=composite_key,
        identity_kind=identity_kind,
        title=title,
        artists=artists,
        artist_display=artist_display,
        album=album,
        album_id=album_id,
        album_url=album_url,
        song_url=song_url,
        duration_ms=duration_ms,
        duration_text=duration_text,
        raw_genres=(),
        genres=(),
        genre_source=None,
        source=source_collection,
        source_url=_sanitize_source_url(source_url),
        metadata_warnings=tuple(warnings),
    )


def verify_favourite_songs_source(page: Any) -> str:
    """Confirm the active page is Apple Music's Favourite Songs collection.

    Reads live ``window.location.href`` (avoiding stale SPA ``page.url`` values),
    verifies the visible ``<h1>`` matches Favourite Songs, and checks for either a
    ``/library/playlist/`` URL (or local ``file://`` fixture) or an active rendered
    tracklist (column header + track rows) when Apple Music's SPA lags behind on
    ``/home``. Raises ``SourceVerificationError`` if identity cannot be confirmed.
    """
    fallback_url = str(getattr(page, "url", ""))
    dom_info: dict[str, Any] = page.evaluate(
        """() => {
          const h1 = document.querySelector('main h1, h1');
          const heading = h1 ? (h1.innerText || h1.textContent || '').trim() : '';
          const hasHeader = !!document.querySelector('[data-testid="tracklist-column-header"]');
          const rowCount = document.querySelectorAll('[data-testid="track-list-item"]').length;
          return {
            liveUrl: window.location.href || '',
            heading,
            hasHeader,
            rowCount,
          };
        }"""
    )

    live_url = str(dom_info.get("liveUrl") or fallback_url)
    parsed = urlsplit(live_url)
    path = parsed.path

    h1_text = str(dom_info.get("heading", ""))
    normalized_heading = normalize_key(h1_text)
    has_header = bool(dom_info.get("hasHeader", False))
    row_count = int(dom_info.get("rowCount", 0))

    is_playlist_url = "/library/playlist/" in path or parsed.scheme == "file"
    is_heading_match = normalized_heading in {"favourite songs", "favorite songs"}
    is_spa_tracklist_ready = has_header and row_count > 0

    if not is_heading_match or not (is_playlist_url or is_spa_tracklist_ready):
        raise SourceVerificationError(
            "Active page could not be verified as Favourite Songs "
            f"(heading={h1_text!r}, path={path!r}, rows={row_count}, "
            f"tracklist_header={has_header}). Click 'Favourite Songs' in the left sidebar, "
            "wait for the song list to appear, and try again."
        )

    return _sanitize_source_url(live_url) or path


def extract_collection(
    page: Any,
    *,
    step_ratio: float = 0.8,
    settle_ms: int = 1500,
    stable_checks_required: int = 4,
    max_steps: int = 120,
    verify_source: bool = True,
) -> CollectionExport:
    """Extract all tracks via incremental scrolling of the nested tracklist container.

    Uses ``div#scrollable-page[data-testid="main-section"]`` and stops only after
    ``stable_checks_required`` (3..5) consecutive checks at the bottom with zero new
    unique records and zero ``scrollHeight`` growth.
    """
    if not (0.2 <= step_ratio <= 0.95):
        raise ValueError("step_ratio must be between 0.2 and 0.95")
    if not (3 <= stable_checks_required <= 5):
        raise ValueError("stable_checks_required must be between 3 and 5")
    if settle_ms < 0:
        raise ValueError("settle_ms must be >= 0")

    source_url = (
        verify_favourite_songs_source(page)
        if verify_source
        else _sanitize_source_url(str(getattr(page, "url", "")))
    )

    container_exists = bool(
        page.evaluate("(sel) => !!document.querySelector(sel)", SCROLL_CONTAINER_SELECTOR)
    )
    if not container_exists:
        raise ExtractionError(
            f"Scroll container not found: {SCROLL_CONTAINER_SELECTOR}. "
            "Verify the Apple Music Favourite Songs tracklist is open."
        )

    # Start from the top of the scroll container.
    page.evaluate(
        "(sel) => { const el = document.querySelector(sel); if (el) el.scrollTop = 0; }",
        SCROLL_CONTAINER_SELECTOR,
    )
    if settle_ms:
        page.wait_for_timeout(min(settle_ms, 800))

    songs_by_key: dict[str, Song] = {}
    ordered_keys: list[str] = []
    total_raw_sightings = 0
    duplicate_sightings = 0
    stable_bottom_checks = 0
    last_scroll_height = 0
    steps_taken = 0
    stopped_reason = "max_steps_reached"
    previous_dom_keys: set[str] = set()
    unmounted_detected = False

    selector_args = {
        "rowSelector": TRACK_ROW_SELECTOR,
        "titleSelector": TRACK_TITLE_SELECTOR,
        "artistSelector": TRACK_ARTIST_TEXT_SELECTOR,
        "albumSelector": TRACK_ALBUM_TEXT_SELECTOR,
        "durationSelector": TRACK_DURATION_SELECTOR,
    }

    for _step in range(max_steps):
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
            SCROLL_CONTAINER_SELECTOR,
        )
        if metrics is None:
            raise ExtractionError("Scroll container disappeared during extraction.")

        raw_rows: list[dict[str, Any]] = page.evaluate(_SNAPSHOT_ROWS_SCRIPT, selector_args)
        current_dom_keys: set[str] = set()
        new_unique_this_step = 0

        for raw_row in raw_rows:
            song = build_song_from_raw_row(
                raw_row,
                source_collection=FAVOURITE_SONGS_LABEL,
                source_url=source_url,
            )
            if not song.title and not song.artist_display:
                continue

            total_raw_sightings += 1
            key = song.canonical_key
            current_dom_keys.add(key)

            if key in songs_by_key:
                duplicate_sightings += 1
                # Keep whichever sighting has richer catalog link metadata.
                songs_by_key[key] = _prefer_richer_song(songs_by_key[key], song)
            else:
                songs_by_key[key] = song
                ordered_keys.append(key)
                new_unique_this_step += 1

        if previous_dom_keys and (previous_dom_keys - current_dom_keys):
            unmounted_detected = True
        previous_dom_keys = current_dom_keys

        steps_taken += 1
        scroll_height = metrics["scrollHeight"]
        at_bottom = metrics["scrollTop"] + metrics["clientHeight"] >= scroll_height - 10
        scroll_grew = scroll_height > last_scroll_height + 5
        last_scroll_height = max(last_scroll_height, scroll_height)

        if at_bottom and new_unique_this_step == 0 and not scroll_grew:
            stable_bottom_checks += 1
        else:
            stable_bottom_checks = 0

        if stable_bottom_checks >= stable_checks_required:
            stopped_reason = f"bottom_stable_{stable_checks_required}_checks"
            break

        page.evaluate(
            """({ sel, ratio }) => {
              const el = document.querySelector(sel);
              if (!el) return;
              const delta = Math.max(100, Math.round(el.clientHeight * ratio));
              el.scrollTop = Math.min(el.scrollHeight, el.scrollTop + delta);
              el.dispatchEvent(new Event("scroll"));
            }""",
            {"sel": SCROLL_CONTAINER_SELECTOR, "ratio": step_ratio},
        )
        if settle_ms:
            page.wait_for_timeout(settle_ms)

    songs = tuple(songs_by_key[k] for k in ordered_keys)
    stats = build_extraction_stats(
        songs,
        duplicate_sightings=duplicate_sightings,
        total_raw_sightings=total_raw_sightings,
        scroll_steps=steps_taken,
        stopped_reason=stopped_reason,
        displayed_total_count=None,
        unmounted_detected=unmounted_detected,
    )

    return CollectionExport(
        schema_version=SCHEMA_VERSION,
        captured_at_utc=datetime.now(UTC).isoformat(timespec="seconds"),
        source_collection=FAVOURITE_SONGS_LABEL,
        source_url=source_url,
        stats=stats,
        songs=songs,
    )


def build_extraction_stats(
    songs: Sequence[Song],
    *,
    duplicate_sightings: int,
    total_raw_sightings: int,
    scroll_steps: int,
    stopped_reason: str,
    displayed_total_count: int | None,
    unmounted_detected: bool = False,
    extra_limitations: Sequence[str] = (),
) -> ExtractionStats:
    """Compute audit statistics and known limitations for a ``CollectionExport``."""
    weak_count = sum(1 for s in songs if s.identity_kind == "weak_identity")
    ambiguous_count = sum(1 for s in songs if "ambiguous_artists" in s.metadata_warnings)
    missing_album_count = sum(1 for s in songs if not s.album_url)
    missing_genre_count = sum(1 for s in songs if not s.genres)

    limitations: list[str] = [NO_TOTAL_COUNT_LIMITATION]
    if weak_count:
        limitations.append(
            f"{weak_count} track(s) lacked catalog ID links and use weak composite keys."
        )
    if missing_album_count:
        limitations.append(
            f"{missing_album_count} track(s) lacked direct album links in the tracklist; "
            "linked songs require a 2-hop song -> album lookup for genre enrichment."
        )
    if unmounted_detected:
        limitations.append(
            "Some track rows unmounted during scrolling (virtualization detected); "
            "incremental deduplication retained previously seen records."
        )
    if stopped_reason == "max_steps_reached":
        limitations.append("Extraction stopped at max_steps before confirming a stable bottom.")
    for item in extra_limitations:
        if item not in limitations:
            limitations.append(item)

    return ExtractionStats(
        unique_track_count=len(songs),
        duplicate_sightings=duplicate_sightings,
        total_raw_sightings=total_raw_sightings,
        catalog_id_count=len(songs) - weak_count,
        weak_identity_count=weak_count,
        ambiguous_artist_count=ambiguous_count,
        missing_album_link_count=missing_album_count,
        missing_genre_count=missing_genre_count,
        scroll_steps=scroll_steps,
        stopped_reason=stopped_reason,
        displayed_total_count=displayed_total_count,
        limitations=tuple(limitations),
    )


def _prefer_richer_song(existing: Song, candidate: Song) -> Song:
    """Keep the sighting carrying more catalog link metadata without losing genres."""
    existing_score = (
        int(existing.track_id is not None),
        int(existing.album_url is not None),
        len(existing.artists),
        len(existing.raw_genres),
    )
    candidate_score = (
        int(candidate.track_id is not None),
        int(candidate.album_url is not None),
        len(candidate.artists),
        len(candidate.raw_genres),
    )
    return candidate if candidate_score > existing_score else existing


def _sanitize_source_url(raw_url: str | None) -> str | None:
    if not raw_url:
        return None
    parts = urlsplit(raw_url)
    if parts.scheme in {"http", "https"}:
        return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
    if parts.scheme == "file":
        return "file://<local-fixture>"
    return None
