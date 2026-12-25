"""Optional read-only album genre enrichment with album-ID caching.

Policy (approved after Phase 0):
1. Prefer ``MusicAlbum`` JSON-LD ``genre`` embedded in the public album page HTML.
2. Fall back to the visible album header subtitle (``<Genre> · <Year>``).
3. Preserve original raw genre labels on ``Song.raw_genres``.
4. Exclude generic values (such as ``Music``) from ``Song.genres`` used for grouping.
5. Cache album metadata strictly by numeric album catalog ID to avoid repeated fetches.
6. Support 2-hop lookup (``song_url`` -> ``album_url``) for lazy-loaded rows lacking
   direct album links in the tracklist.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from contextlib import suppress
from datetime import UTC, datetime
from typing import Any, Literal
from urllib.parse import urljoin, urlsplit, urlunsplit

from apple_music_organizer.extraction.library_extractor import (
    build_extraction_stats,
    extract_catalog_id,
)
from apple_music_organizer.extraction.selectors import (
    ALBUM_HEADER_SELECTOR,
    SONG_PAGE_ALBUM_LINK_SELECTOR,
)
from apple_music_organizer.models.song import AlbumMetadata, CollectionExport, Song
from apple_music_organizer.processing.normalize import (
    filter_generic_genres,
    normalize_key,
    normalize_text,
)

# Matches e.g. "Alternative · 2026" or "Hip-Hop/Rap • 2013" (with normal or narrow NBSP).
_SUBTITLE_GENRE_YEAR_RE = re.compile(r"^(?P<genre>[^·•|]+?)\s*[·•]\s*(?P<year>(?:19|20)\d{2})$")

_READ_ALBUM_GENRE_SCRIPT = """
(headerSelector) => {
  const jsonLd = Array.from(document.querySelectorAll('script[type="application/ld+json"]'))
    .map((el) => el.textContent || "")
    .filter(Boolean);

  const header =
    document.querySelector(headerSelector) || document.querySelector("main") || document.body;
  const subtitleLines = [];
  if (header) {
    for (const el of header.querySelectorAll("div, p, span, h2, h3")) {
      if (el.children.length > 0) continue;
      const text = (el.innerText || el.textContent || "").trim();
      if (text && text.length <= 120 && !subtitleLines.includes(text)) {
        subtitleLines.push(text);
      }
      if (subtitleLines.length >= 25) break;
    }
  }
  return { jsonLd, subtitleLines };
}
"""

ProgressCallback = Callable[[int, int, str], None]


def parse_album_genre_json_ld(
    raw_json_ld_blocks: Sequence[str | dict[str, Any]],
) -> tuple[str, ...]:
    """Extract ordered, deduplicated ``genre`` strings from ``MusicAlbum`` JSON-LD."""
    seen: set[str] = set()
    genres: list[str] = []

    for block in raw_json_ld_blocks:
        parsed: Any
        if isinstance(block, str):
            try:
                parsed = json.loads(block)
            except json.JSONDecodeError:
                continue
        else:
            parsed = block

        candidates = parsed if isinstance(parsed, list) else [parsed]
        for obj in candidates:
            if not isinstance(obj, dict):
                continue
            obj_type = obj.get("@type")
            types = obj_type if isinstance(obj_type, list) else [obj_type]
            if "MusicAlbum" not in types:
                continue
            raw_genre = obj.get("genre")
            items = (
                raw_genre
                if isinstance(raw_genre, list)
                else [raw_genre]
                if isinstance(raw_genre, str)
                else []
            )
            for item in items:
                if not isinstance(item, str):
                    continue
                cleaned = normalize_text(item)
                if not cleaned:
                    continue
                key = normalize_key(cleaned)
                if key not in seen:
                    seen.add(key)
                    genres.append(cleaned)

    return tuple(genres)


def parse_album_subtitle_genre(subtitle_lines: Sequence[str]) -> str | None:
    """Extract primary genre from visible album header subtitle lines (``Genre · Year``)."""
    for line in subtitle_lines:
        # Normalize non-breaking spaces (\xa0, \u202f) before regex matching.
        cleaned = normalize_text(line.replace("\u202f", " ").replace("\xa0", " "))
        match = _SUBTITLE_GENRE_YEAR_RE.match(cleaned)
        if match:
            genre = normalize_text(match.group("genre"))
            if genre:
                return genre
    return None


def select_album_genres(
    raw_json_ld_blocks: Sequence[str | dict[str, Any]],
    subtitle_lines: Sequence[str],
) -> tuple[tuple[str, ...], Literal["json_ld", "subtitle", "none"], str | None]:
    """Choose raw album genres using JSON-LD first, then visible subtitle fallback."""
    ld_genres = parse_album_genre_json_ld(raw_json_ld_blocks)
    subtitle_genre = parse_album_subtitle_genre(subtitle_lines)

    if ld_genres:
        return ld_genres, "json_ld", subtitle_genre
    if subtitle_genre:
        return (subtitle_genre,), "subtitle", subtitle_genre
    return (), "none", None


def enrich_songs_with_genres(
    context: Any,
    export: CollectionExport,
    cache: dict[str, AlbumMetadata],
    *,
    delay_ms: int = 800,
    max_albums: int | None = None,
    page_timeout_ms: int = 30_000,
    progress_callback: ProgressCallback | None = None,
    checkpoint_callback: Callable[[], object] | None = None,
    checkpoint_every: int = 10,
) -> tuple[CollectionExport, int]:
    """Enrich songs with album genres via read-only navigation and album-ID caching.

    Returns ``(enriched_export, albums_fetched_count)``.
    """
    enriched_songs: list[Song] = []
    albums_fetched = 0
    total_songs = len(export.songs)
    tab = context.new_page()
    try:
        for index, song in enumerate(export.songs, start=1):
            album_id = song.album_id
            album_url = song.album_url

            # No direct catalog links -> cannot enrich without guessing or searching.
            if not album_url and not song.song_url:
                enriched_songs.append(
                    song.with_genres(
                        raw_genres=song.raw_genres,
                        genres=filter_generic_genres(song.raw_genres),
                        genre_source=song.genre_source or "none",
                        add_warnings=("unlinked_no_album_lookup", "missing_genre")
                        if not song.raw_genres
                        else ("unlinked_no_album_lookup",),
                    )
                )
                continue

            # 2-hop lookup for lazy-loaded rows that expose song_url but omit album_url.
            if not album_url and song.song_url:
                if max_albums is not None and albums_fetched >= max_albums:
                    enriched_songs.append(song)
                    continue
                resolved_id, resolved_url = _resolve_album_from_song_page(
                    tab, song.song_url, page_timeout_ms=page_timeout_ms, delay_ms=delay_ms
                )
                if resolved_url:
                    album_id = resolved_id
                    album_url = resolved_url
                else:
                    enriched_songs.append(
                        song.with_genres(
                            raw_genres=song.raw_genres,
                            genres=filter_generic_genres(song.raw_genres),
                            genre_source="none",
                            add_warnings=("album_link_not_found", "missing_genre"),
                        )
                    )
                    continue

            if not album_url:
                enriched_songs.append(song)
                continue

            cache_key = album_id or extract_catalog_id(album_url, "album") or album_url
            album_meta = cache.get(cache_key)

            if album_meta is None:
                if max_albums is not None and albums_fetched >= max_albums:
                    enriched_songs.append(
                        song.with_genres(
                            raw_genres=song.raw_genres,
                            genres=filter_generic_genres(song.raw_genres),
                            genre_source=song.genre_source or "none",
                            album_id=album_id,
                            album_url=album_url,
                        )
                    )
                    continue
                album_meta = _fetch_album_metadata(
                    tab,
                    album_id=cache_key,
                    album_url=album_url,
                    page_timeout_ms=page_timeout_ms,
                    delay_ms=delay_ms,
                )
                cache[cache_key] = album_meta
                albums_fetched += 1
                if progress_callback:
                    progress_callback(index, total_songs, f"fetched album {cache_key}")
                if (
                    checkpoint_callback
                    and checkpoint_every > 0
                    and albums_fetched % checkpoint_every == 0
                ):
                    checkpoint_callback()
            elif progress_callback:
                progress_callback(index, total_songs, f"cache hit {cache_key}")

            filtered_genres = filter_generic_genres(album_meta.raw_genres)
            remove_warnings = (
                frozenset({"missing_genre", "album_link_not_found"})
                if filtered_genres
                else frozenset({"album_link_not_found"})
            )
            add_warnings = () if filtered_genres else ("missing_genre",)

            enriched_songs.append(
                song.with_genres(
                    raw_genres=album_meta.raw_genres,
                    genres=filtered_genres,
                    genre_source=album_meta.source,
                    album_id=album_id or cache_key,
                    album_url=album_url,
                    add_warnings=add_warnings,
                    remove_warnings=remove_warnings,
                )
            )
    finally:
        tab.close()

    enriched_tuple = tuple(enriched_songs)
    extra_notes: list[str] = list(export.stats.limitations)
    note = (
        f"Optional album genre enrichment pass cached {len(cache)} album(s) "
        f"({albums_fetched} newly fetched in this run)."
    )
    extra_notes.append(note)

    new_stats = build_extraction_stats(
        enriched_tuple,
        duplicate_sightings=export.stats.duplicate_sightings,
        total_raw_sightings=export.stats.total_raw_sightings,
        scroll_steps=export.stats.scroll_steps,
        stopped_reason=export.stats.stopped_reason,
        displayed_total_count=export.stats.displayed_total_count,
        extra_limitations=extra_notes,
    )
    return (
        CollectionExport(
            schema_version=export.schema_version,
            captured_at_utc=export.captured_at_utc,
            source_collection=export.source_collection,
            source_url=export.source_url,
            stats=new_stats,
            songs=enriched_tuple,
        ),
        albums_fetched,
    )


def _resolve_album_from_song_page(
    tab: Any,
    song_url: str,
    *,
    page_timeout_ms: int,
    delay_ms: int,
) -> tuple[str | None, str | None]:
    tab.goto(song_url, wait_until="domcontentloaded", timeout=page_timeout_ms)
    wait_timeout = min(page_timeout_ms, 10_000)
    raw_href: str | None = None
    # Two bounded attempts avoid reading empty hrefs or slow SPA hydration on /song/ pages.
    for attempt in range(2):
        if hasattr(tab, "locator"):
            with suppress(Exception):
                tab.locator(SONG_PAGE_ALBUM_LINK_SELECTOR).first.wait_for(
                    state="attached",
                    timeout=wait_timeout if attempt == 0 else 3_000,
                )
        elif delay_ms:
            tab.wait_for_timeout(delay_ms)
        raw_href = tab.evaluate(
            """(sel) => {
              const el = document.querySelector(sel);
              if (!el) return null;
              const direct = el.getAttribute("href");
              if (direct) return direct;
              const nested = el.querySelector && el.querySelector("a[href]");
              return nested ? nested.getAttribute("href") : null;
            }""",
            SONG_PAGE_ALBUM_LINK_SELECTOR,
        )
        if raw_href:
            break
        if hasattr(tab, "wait_for_timeout"):
            tab.wait_for_timeout(1500)
    if not raw_href:
        return None, None
    resolved = urljoin(str(tab.url), raw_href)
    parts = urlsplit(resolved)
    if parts.scheme in {"http", "https"}:
        clean_url = urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
    else:
        clean_url = resolved
    return extract_catalog_id(parts.path, "album"), clean_url


def _fetch_album_metadata(
    tab: Any,
    *,
    album_id: str,
    album_url: str,
    page_timeout_ms: int,
    delay_ms: int,
) -> AlbumMetadata:
    tab.goto(album_url, wait_until="domcontentloaded", timeout=page_timeout_ms)
    wait_timeout = min(page_timeout_ms, 8_000)
    if hasattr(tab, "locator"):
        with suppress(Exception):
            tab.locator(
                'script[type="application/ld+json"], ' + ALBUM_HEADER_SELECTOR
            ).first.wait_for(
                state="attached",
                timeout=wait_timeout,
            )
    elif delay_ms:
        tab.wait_for_timeout(delay_ms)
    raw_data: dict[str, Any] = tab.evaluate(_READ_ALBUM_GENRE_SCRIPT, ALBUM_HEADER_SELECTOR)
    raw_genres, source, subtitle_text = select_album_genres(
        list(raw_data.get("jsonLd", ())),
        list(raw_data.get("subtitleLines", ())),
    )
    return AlbumMetadata(
        album_id=album_id,
        album_url=album_url,
        raw_genres=raw_genres,
        source=source,
        fetched_at_utc=datetime.now(UTC).isoformat(timespec="seconds"),
        subtitle_text=subtitle_text,
    )
