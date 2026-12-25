"""Centralized UI role and selector inventory.

Selectors marked ``verified`` were confirmed during the live Phase 0 read-only
probe against the official Apple Music web player (see local gitignored
``reports/feasibility.md``).
"""

from __future__ import annotations

from dataclasses import dataclass

# Verified Phase 0 selectors (official Apple Music web player).
SCROLL_CONTAINER_SELECTOR = 'div#scrollable-page[data-testid="main-section"]'
TRACK_ROW_SELECTOR = '[data-testid="track-list-item"]'
TRACK_TITLE_SELECTOR = '[data-testid="track-title"]'
TRACK_ARTIST_TEXT_SELECTOR = (
    '[data-testid="track-title-by-line"], [data-testid="track-column-secondary"]'
)
TRACK_ALBUM_TEXT_SELECTOR = '[data-testid="track-column-tertiary"]'
TRACK_DURATION_SELECTOR = '[data-testid="track-duration"]'
SONG_PAGE_ALBUM_LINK_SELECTOR = (
    '[data-testid="song-subtitle-album-link"] a[href], '
    'a[data-testid="song-subtitle-album-link"], '
    'main a[href*="/album/"]'
)
ALBUM_HEADER_SELECTOR = '[data-testid="container-detail-header"], header'


@dataclass(frozen=True, slots=True)
class SelectorEntry:
    """Metadata describing a selector or role inspected by the project."""

    name: str
    query: str
    rationale: str
    status: str  # "generic-probe" | "unverified" | "verified"


PROBE_ROLES: tuple[SelectorEntry, ...] = (
    SelectorEntry(
        name="main_landmark",
        query="main",
        rationale="Locate the primary content area containing the active view.",
        status="generic-probe",
    ),
    SelectorEntry(
        name="headings",
        query="h1, h2, h3, [role='heading']",
        rationale="Inspect visible collection title and section labels for source verification.",
        status="generic-probe",
    ),
    SelectorEntry(
        name="collection_containers",
        query=(
            "[role='list'], [role='listitem'], [role='table'], [role='rowgroup'], "
            "[role='row'], [role='grid'], [role='gridcell'], [role='columnheader'], article"
        ),
        rationale="Discover how tracks are structurally rendered without assuming [role='row'].",
        status="generic-probe",
    ),
    SelectorEntry(
        name="navigation_links",
        query="a[href]",
        rationale="Identify visible artist/album/song/playlist link patterns (path prefixes only).",
        status="generic-probe",
    ),
)

VERIFIED_SELECTORS: tuple[SelectorEntry, ...] = (
    SelectorEntry(
        name="scroll_container",
        query=SCROLL_CONTAINER_SELECTOR,
        rationale="Nested scrollable tracklist container identified in Phase 0 Investigation 3.",
        status="verified",
    ),
    SelectorEntry(
        name="track_row",
        query=TRACK_ROW_SELECTOR,
        rationale="Track row container holding visible metadata, links, and row controls.",
        status="verified",
    ),
    SelectorEntry(
        name="track_title",
        query=TRACK_TITLE_SELECTOR,
        rationale="Visible song title text present on both catalog-linked and unlinked rows.",
        status="verified",
    ),
    SelectorEntry(
        name="track_artist_text",
        query=TRACK_ARTIST_TEXT_SELECTOR,
        rationale="Visible artist column fallback when structured /artist/ links are absent.",
        status="verified",
    ),
    SelectorEntry(
        name="track_album_text",
        query=TRACK_ALBUM_TEXT_SELECTOR,
        rationale="Visible album text present even when /album/ links are omitted past row 100.",
        status="verified",
    ),
    SelectorEntry(
        name="track_duration",
        query=TRACK_DURATION_SELECTOR,
        rationale="Visible MM:SS / H:MM:SS track duration used in conservative composite keys.",
        status="verified",
    ),
    SelectorEntry(
        name="song_page_album_link",
        query=SONG_PAGE_ALBUM_LINK_SELECTOR,
        rationale="2-hop album link on /song/ pages for lazy-loaded rows lacking /album/ links.",
        status="verified",
    ),
    SelectorEntry(
        name="album_header",
        query=ALBUM_HEADER_SELECTOR,
        rationale="Visible album header subtitle containing '<Primary Genre> · <Year>' fallback.",
        status="verified",
    ),
)

CANDIDATE_ROW_QUERIES: tuple[str, ...] = (
    "[role='row']",
    "[role='listitem']",
    "tr",
    "article",
)
