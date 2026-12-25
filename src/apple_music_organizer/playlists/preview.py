"""Dry-run preview planner, CSV/JSON exports, and human-readable Markdown summary."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from apple_music_organizer.config import PLAYLIST_PREFIX, AppConfig
from apple_music_organizer.models.groups import (
    OrganizationPlan,
    PlaylistCategory,
    PlaylistProposal,
)
from apple_music_organizer.models.song import SCHEMA_VERSION, ExtractionStats, Song
from apple_music_organizer.processing.artist_grouper import group_by_artist
from apple_music_organizer.processing.genre_grouper import (
    UNKNOWN_GENRE_LABEL,
    effective_exact_genres,
    group_by_broad_genre,
    group_by_exact_genre,
)
from apple_music_organizer.storage.json_store import (
    write_csv_atomic,
    write_json_atomic,
    write_text_atomic,
)

_CATEGORY_PREFIXES: dict[PlaylistCategory, str] = {
    "artist": f"{PLAYLIST_PREFIX}Artist - ",
    "exact_genre": f"{PLAYLIST_PREFIX}Genre - ",
    "broad_genre": f"{PLAYLIST_PREFIX}Broad Genre - ",
}


def format_playlist_name(category: PlaylistCategory, label: str) -> str:
    """Build the standardized ``AMO - ...`` playlist name for a group."""
    return f"{_CATEGORY_PREFIXES[category]}{label}"


def _build_proposals(
    category: PlaylistCategory,
    grouped: Mapping[str, Sequence[Song]],
) -> tuple[PlaylistProposal, ...]:
    proposals: list[PlaylistProposal] = []
    for label, members in grouped.items():
        track_keys = tuple(song.canonical_key for song in members)
        weak_count = sum(1 for song in members if song.identity_kind == "weak_identity")
        proposals.append(
            PlaylistProposal(
                name=format_playlist_name(category, label),
                category=category,
                label=label,
                track_keys=track_keys,
                weak_identity_count=weak_count,
            )
        )
    return tuple(proposals)


def build_organization_plan(
    songs: Sequence[Song],
    genre_mapping: Mapping[str, Sequence[str]],
    *,
    source_track_count: int | None = None,
) -> OrganizationPlan:
    """Create a read-only dry-run ``OrganizationPlan`` from normalized songs."""
    artist_groups = group_by_artist(songs)
    exact_groups = group_by_exact_genre(songs)
    broad_groups, unmapped_genres = group_by_broad_genre(songs, genre_mapping)

    missing_genre_keys: list[str] = []
    weak_identity_keys: list[str] = []
    ambiguous_artist_keys: list[str] = []
    unresolved_records: list[dict[str, Any]] = []

    for song in songs:
        key = song.canonical_key
        eff_genres = effective_exact_genres(song)
        is_missing_genre = eff_genres == [UNKNOWN_GENRE_LABEL]
        is_weak = song.identity_kind == "weak_identity"
        is_ambiguous = "ambiguous_artists" in song.metadata_warnings

        if is_missing_genre:
            missing_genre_keys.append(key)
        if is_weak:
            weak_identity_keys.append(key)
        if is_ambiguous:
            ambiguous_artist_keys.append(key)

        if is_weak or is_ambiguous or is_missing_genre or song.metadata_warnings:
            unresolved_records.append(
                {
                    "track_key": key,
                    "title": song.title,
                    "artist_display": song.artist_display,
                    "album": song.album or "",
                    "identity_kind": song.identity_kind,
                    "warnings": list(song.metadata_warnings),
                }
            )

    return OrganizationPlan(
        schema_version=SCHEMA_VERSION,
        generated_at_utc=datetime.now(UTC).isoformat(timespec="seconds"),
        source_track_count=source_track_count if source_track_count is not None else len(songs),
        artist_groups=_build_proposals("artist", artist_groups),
        exact_genre_groups=_build_proposals("exact_genre", exact_groups),
        broad_genre_groups=_build_proposals("broad_genre", broad_groups),
        unmapped_genres=tuple(unmapped_genres),
        missing_genre_keys=tuple(missing_genre_keys),
        weak_identity_keys=tuple(weak_identity_keys),
        ambiguous_artist_keys=tuple(ambiguous_artist_keys),
        unresolved_records=tuple(unresolved_records),
    )


def render_dry_run_summary(
    plan: OrganizationPlan,
    stats: ExtractionStats | None = None,
    *,
    selection_applied: bool = False,
) -> str:
    """Format a human-readable Markdown dry-run summary report."""
    total_proposed = (
        len(plan.artist_groups) + len(plan.exact_genre_groups) + len(plan.broad_genre_groups)
    )
    mode_notice = (
        "> **Selected-only dry-run plan:** Showing ONLY playlists explicitly chosen by the user. "
        "No Apple Music playlists were created, edited, or deleted."
        if selection_applied
        else "> **Read-only discovery inventory:** No playlists are created automatically. "
        "Run `amo select` to choose specific artists/genres before any future creation."
    )
    lines: list[str] = [
        "# Apple Music Organizer — Dry-Run Preview",
        "",
        mode_notice,
        "",
        f"- **Generated (UTC):** `{plan.generated_at_utc}`",
        f"- **Tracks analyzed:** {plan.source_track_count}",
        f"- **Proposed playlists:** {total_proposed}",
        f"  - Artist playlists (`AMO - Artist - ...`): {len(plan.artist_groups)}",
        f"  - Exact genre playlists (`AMO - Genre - ...`): {len(plan.exact_genre_groups)}",
        f"  - Broad genre playlists (`AMO - Broad Genre - ...`): {len(plan.broad_genre_groups)}",
        f"- **Tracks assigned `Unknown Genre`:** {len(plan.missing_genre_keys)}",
        f"- **Tracks with `weak_identity`:** {len(plan.weak_identity_keys)}",
        f"- **Tracks with `ambiguous_artists`:** {len(plan.ambiguous_artist_keys)}",
        f"- **Unmapped exact genres:** {len(plan.unmapped_genres)}",
        "",
    ]

    if stats is not None:
        lines.extend(
            [
                "## Extraction Metrics",
                "",
                f"- **Unique tracks:** {stats.unique_track_count}",
                f"- **Duplicate DOM sightings skipped:** {stats.duplicate_sightings}",
                f"- **Raw sightings scanned:** {stats.total_raw_sightings}",
                f"- **Catalog IDs:** {stats.catalog_id_count}",
                f"- **Missing album links (tracklist):** {stats.missing_album_link_count}",
                f"- **Scroll steps:** {stats.scroll_steps} (`{stats.stopped_reason}`)",
                "",
            ]
        )
        if stats.limitations:
            lines.append("### Known Extraction Limitations")
            lines.append("")
            for note in stats.limitations:
                lines.append(f"- {note}")
            lines.append("")

    for heading, proposals in (
        ("Proposed Artist Playlists", plan.artist_groups),
        ("Proposed Exact Genre Playlists", plan.exact_genre_groups),
        ("Proposed Broad Genre Playlists", plan.broad_genre_groups),
    ):
        lines.extend([f"## {heading}", ""])
        if not proposals:
            lines.append("- None.")
            lines.append("")
            continue
        lines.append("| Playlist | Tracks | Weak IDs |")
        lines.append("|---|---:|---:|")
        for prop in proposals:
            lines.append(f"| `{prop.name}` | {prop.track_count} | {prop.weak_identity_count} |")
        lines.append("")

    lines.extend(["## Unmapped Exact Genres", ""])
    if plan.unmapped_genres:
        lines.append("| Exact Genre | Tracks |")
        lines.append("|---|---:|")
        for entry in plan.unmapped_genres:
            lines.append(f"| `{entry.genre}` | {entry.track_count} |")
    else:
        lines.append("- All exact genres are mapped.")
    lines.append("")

    lines.extend(["## Unresolved / Flagged Tracks", ""])
    if plan.unresolved_records:
        lines.append("| Track Key | Title | Artist | Warnings |")
        lines.append("|---|---|---|---|")
        for record in plan.unresolved_records:
            warnings = ", ".join(record["warnings"])
            lines.append(
                f"| `{record['track_key']}` | {record['title']} | "
                f"{record['artist_display']} | {warnings} |"
            )
    else:
        lines.append("- None.")
    lines.append("")

    lines.extend(
        [
            "## Playlist Mutation Status",
            "",
            "- **Dry-run preview only.** No Apple Music playlists were modified by this command. "
            "Use `amo --browser chrome --storefront <code> sync --apply` after confirming "
            "your selection to create or update AMO-owned playlists (`--remove-stale` is Phase 5).",
            "",
        ]
    )

    return "\n".join(lines)


def write_group_outputs(
    plan: OrganizationPlan,
    *,
    config: AppConfig,
) -> dict[str, Path]:
    """Write machine-readable JSON group files and unmapped-genres CSV atomically."""
    artist_path = write_json_atomic(
        config.artist_groups_path,
        {
            "schema_version": plan.schema_version,
            "generated_at_utc": plan.generated_at_utc,
            "category": "artist",
            "groups": [p.to_dict() for p in plan.artist_groups],
        },
    )
    exact_path = write_json_atomic(
        config.exact_genre_groups_path,
        {
            "schema_version": plan.schema_version,
            "generated_at_utc": plan.generated_at_utc,
            "category": "exact_genre",
            "groups": [p.to_dict() for p in plan.exact_genre_groups],
        },
    )
    broad_path = write_json_atomic(
        config.broad_genre_groups_path,
        {
            "schema_version": plan.schema_version,
            "generated_at_utc": plan.generated_at_utc,
            "category": "broad_genre",
            "groups": [p.to_dict() for p in plan.broad_genre_groups],
        },
    )
    unmapped_path = write_csv_atomic(
        config.unmapped_genres_csv_path,
        ("exact_genre", "normalized_genre", "track_count"),
        ((e.genre, e.normalized_genre, e.track_count) for e in plan.unmapped_genres),
    )
    return {
        "artist_groups": artist_path,
        "exact_genre_groups": exact_path,
        "broad_genre_groups": broad_path,
        "unmapped_genres": unmapped_path,
    }


def write_preview_outputs(
    plan: OrganizationPlan,
    *,
    config: AppConfig,
    stats: ExtractionStats | None = None,
    selection_applied: bool = False,
) -> dict[str, Path]:
    """Write all group exports plus dry-run CSV reports and Markdown summary."""
    outputs = write_group_outputs(plan, config=config)

    status_label = "selected_dry_run" if selection_applied else "discovery_inventory"
    preview_rows = [
        (
            prop.category,
            prop.name,
            prop.label,
            prop.track_count,
            prop.weak_identity_count,
            status_label,
        )
        for prop in (*plan.artist_groups, *plan.exact_genre_groups, *plan.broad_genre_groups)
    ]
    outputs["organization_preview"] = write_csv_atomic(
        config.preview_csv_path,
        ("category", "playlist_name", "label", "track_count", "weak_identity_count", "status"),
        preview_rows,
    )

    issue_rows = [
        (
            rec["track_key"],
            rec["title"],
            rec["artist_display"],
            rec["album"],
            rec["identity_kind"],
            "; ".join(rec["warnings"]),
        )
        for rec in plan.unresolved_records
    ]
    outputs["extraction_issues"] = write_csv_atomic(
        config.extraction_issues_csv_path,
        ("track_key", "title", "artist_display", "album", "identity_kind", "warnings"),
        issue_rows,
    )

    outputs["dry_run_summary"] = write_text_atomic(
        config.preview_summary_path,
        render_dry_run_summary(plan, stats=stats, selection_applied=selection_applied),
    )
    return outputs
