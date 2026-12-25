"""Centralized UI role and selector inventory.

Phase 0 rule: DO NOT guess or hardcode production Apple Music selectors before
inspecting the real, authenticated visible DOM. Entries here list generic
accessibility roles queried solely during read-only feasibility probing.
"""

from __future__ import annotations

from dataclasses import dataclass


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

CANDIDATE_ROW_QUERIES: tuple[str, ...] = (
    "[role='row']",
    "[role='listitem']",
    "tr",
    "article",
)
