"""Interactive, searchable user selection for artist and genre playlists.

Core product rule:
- NEVER auto-create playlists for every discovered artist or genre.
- Only explicitly selected artists, exact genres, and broad genres may enter a
  selected dry-run preview or any future write operation.
- All playlist mutations remain disabled (read-only phase).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime

from apple_music_organizer.models.groups import OrganizationPlan, PlaylistProposal
from apple_music_organizer.models.selection import (
    PlaylistSelection,
    SelectionCandidate,
    SelectionCategory,
)
from apple_music_organizer.models.song import SCHEMA_VERSION, Song
from apple_music_organizer.processing.genre_grouper import (
    UNKNOWN_GENRE_LABEL,
    effective_exact_genres,
)
from apple_music_organizer.processing.normalize import normalize_key, normalize_text

InputFn = Callable[[str], str]
OutputFn = Callable[[str], None]

_INDEX_SPLIT_RE = re.compile(r"[,\s]+")
_CATEGORY_LABELS: dict[SelectionCategory, str] = {
    "artist": "Artists",
    "exact_genre": "Exact Genres",
    "broad_genre": "Broad Genres",
}


def list_candidates(
    plan: OrganizationPlan,
    category: SelectionCategory,
) -> tuple[SelectionCandidate, ...]:
    """Return selectable playlist candidates for ``category`` from ``plan``."""
    proposals = _proposals_for_category(plan, category)
    return tuple(
        SelectionCandidate(
            category=category,
            label=prop.label,
            playlist_name=prop.name,
            track_count=prop.track_count,
            weak_identity_count=prop.weak_identity_count,
            track_keys=prop.track_keys,
        )
        for prop in proposals
    )


def search_candidates(
    candidates: Sequence[SelectionCandidate],
    query: str,
) -> tuple[SelectionCandidate, ...]:
    """Filter candidates by case/whitespace-normalized substring match on label."""
    normalized_query = normalize_key(query)
    if not normalized_query:
        return tuple(candidates)
    return tuple(c for c in candidates if normalized_query in normalize_key(c.label))


def preview_candidate_songs(
    candidate: SelectionCandidate,
    songs_by_key: Mapping[str, Song],
) -> list[Song]:
    """Resolve and return ordered ``Song`` records belonging to ``candidate``."""
    seen: set[str] = set()
    tracks: list[Song] = []
    for key in candidate.track_keys:
        if key in seen:
            continue
        seen.add(key)
        song = songs_by_key.get(key)
        if song is not None:
            tracks.append(song)
    return tracks


def build_selection(
    *,
    selected_artists: Sequence[str] = (),
    selected_exact_genres: Sequence[str] = (),
    selected_broad_genres: Sequence[str] = (),
    confirmed: bool = False,
) -> PlaylistSelection:
    """Create a normalized, deduplicated, deterministically sorted ``PlaylistSelection``."""
    return PlaylistSelection(
        schema_version=SCHEMA_VERSION,
        updated_at_utc=datetime.now(UTC).isoformat(timespec="seconds"),
        confirmed=confirmed,
        selected_artists=_dedupe_labels(selected_artists),
        selected_exact_genres=_dedupe_labels(selected_exact_genres),
        selected_broad_genres=_dedupe_labels(selected_broad_genres),
    )


def filter_organization_plan(
    plan: OrganizationPlan,
    selection: PlaylistSelection,
) -> tuple[OrganizationPlan, dict[SelectionCategory, tuple[str, ...]]]:
    """Filter ``plan`` to ONLY explicitly selected artists, exact genres, and broad genres.

    Returns ``(filtered_plan, missing_selected_labels)``. Unselected artists and
    genres are guaranteed to be excluded from ``filtered_plan``.
    """
    filtered_artists, missing_artists = _filter_proposals(
        plan.artist_groups, selection.selected_artists
    )
    filtered_exact, missing_exact = _filter_proposals(
        plan.exact_genre_groups, selection.selected_exact_genres
    )
    filtered_broad, missing_broad = _filter_proposals(
        plan.broad_genre_groups, selection.selected_broad_genres
    )

    selected_track_keys: set[str] = set()
    for proposal in (*filtered_artists, *filtered_exact, *filtered_broad):
        selected_track_keys.update(proposal.track_keys)

    filtered_missing_genre = tuple(k for k in plan.missing_genre_keys if k in selected_track_keys)
    filtered_weak = tuple(k for k in plan.weak_identity_keys if k in selected_track_keys)
    filtered_ambiguous = tuple(k for k in plan.ambiguous_artist_keys if k in selected_track_keys)
    filtered_unresolved = tuple(
        rec for rec in plan.unresolved_records if rec["track_key"] in selected_track_keys
    )

    filtered_plan = OrganizationPlan(
        schema_version=plan.schema_version,
        generated_at_utc=plan.generated_at_utc,
        source_track_count=plan.source_track_count,
        artist_groups=filtered_artists,
        exact_genre_groups=filtered_exact,
        broad_genre_groups=filtered_broad,
        unmapped_genres=plan.unmapped_genres,
        missing_genre_keys=filtered_missing_genre,
        weak_identity_keys=filtered_weak,
        ambiguous_artist_keys=filtered_ambiguous,
        unresolved_records=filtered_unresolved,
    )
    missing: dict[SelectionCategory, tuple[str, ...]] = {
        "artist": missing_artists,
        "exact_genre": missing_exact,
        "broad_genre": missing_broad,
    }
    return filtered_plan, missing


def render_selection_preview(
    filtered_plan: OrganizationPlan,
    songs_by_key: Mapping[str, Song],
) -> str:
    """Format a human-readable preview of selected playlist names, counts, and tracks."""
    proposals = (
        *filtered_plan.artist_groups,
        *filtered_plan.exact_genre_groups,
        *filtered_plan.broad_genre_groups,
    )
    if not proposals:
        return "No playlists selected. Nothing will be created."

    lines = [
        f"Selected playlists ({len(proposals)} total, read-only preview):",
        "",
    ]
    for proposal in proposals:
        weak_note = (
            f", {proposal.weak_identity_count} weak ID" if proposal.weak_identity_count else ""
        )
        lines.append(f"- {proposal.name} ({proposal.track_count} track(s){weak_note})")
        seen: set[str] = set()
        for key in proposal.track_keys:
            if key in seen:
                continue
            seen.add(key)
            song = songs_by_key.get(key)
            if song is None:
                continue
            warn = (
                f" [{', '.join(song.metadata_warnings)}]"
                if "weak_identity" in song.metadata_warnings
                or "ambiguous_artists" in song.metadata_warnings
                else ""
            )
            lines.append(f"    * {song.title} — {song.artist_display}{warn}")
    return "\n".join(lines)


def resolve_selection_from_names(
    plan: OrganizationPlan,
    *,
    artist_names: Sequence[str] = (),
    exact_genre_names: Sequence[str] = (),
    broad_genre_names: Sequence[str] = (),
    confirmed: bool = False,
) -> tuple[PlaylistSelection, dict[SelectionCategory, tuple[str, ...]]]:
    """Match CLI-supplied names against discovered groups preserving canonical spelling."""
    artists, missing_a = _resolve_canonical_labels(plan.artist_groups, artist_names)
    exact, missing_e = _resolve_canonical_labels(plan.exact_genre_groups, exact_genre_names)
    broad, missing_b = _resolve_canonical_labels(plan.broad_genre_groups, broad_genre_names)

    selection = build_selection(
        selected_artists=artists,
        selected_exact_genres=exact,
        selected_broad_genres=broad,
        confirmed=confirmed,
    )
    return selection, {
        "artist": missing_a,
        "exact_genre": missing_e,
        "broad_genre": missing_b,
    }


def build_artist_and_genre_selection(
    plan: OrganizationPlan,
    songs: Sequence[Song],
    artist_labels: Sequence[str],
    *,
    confirmed: bool = False,
) -> PlaylistSelection:
    """Given chosen artist(s), automatically include their exact and broad genres.

    - Artist playlists: ONLY the selected artist(s) (never unselected collaborators).
    - Exact & broad genre playlists: automatically derived from songs belonging to
      the selected artist(s) using the already-computed ``plan`` groups.
    """
    chosen_artists, _ = _resolve_canonical_labels(plan.artist_groups, artist_labels)
    chosen_artist_keys = {normalize_key(label) for label in chosen_artists}
    if not chosen_artist_keys:
        return build_selection(confirmed=confirmed)

    # Collect track keys belonging to the selected artist(s).
    selected_track_keys: set[str] = set()
    for proposal in plan.artist_groups:
        if normalize_key(proposal.label) in chosen_artist_keys:
            selected_track_keys.update(proposal.track_keys)

    # Collect exact genres from those songs (preserving plan's canonical labels).
    exact_by_key = {normalize_key(p.label): p.label for p in plan.exact_genre_groups}
    exact_labels: list[str] = []
    for song in songs:
        if song.canonical_key not in selected_track_keys:
            continue
        for genre in effective_exact_genres(song):
            g_key = normalize_key(genre)
            if g_key in exact_by_key:
                exact_labels.append(exact_by_key[g_key])
            elif g_key == normalize_key(UNKNOWN_GENRE_LABEL):
                exact_labels.append(UNKNOWN_GENRE_LABEL)

    # Collect broad genre playlists that contain at least one selected song.
    broad_labels = [
        proposal.label
        for proposal in plan.broad_genre_groups
        if any(track_key in selected_track_keys for track_key in proposal.track_keys)
    ]

    return build_selection(
        selected_artists=chosen_artists,
        selected_exact_genres=exact_labels,
        selected_broad_genres=broad_labels,
        confirmed=confirmed,
    )


def run_simple_artist_selection(
    plan: OrganizationPlan,
    songs: Sequence[Song],
    *,
    input_fn: InputFn = input,
    output_fn: OutputFn = print,
) -> PlaylistSelection | None:
    """Simple switch-case-style artist picker that auto-separates artist and genres.

    User picks artist number(s) (e.g. ``1`` or ``1,3``) or types part of an artist
    name to filter the numbered list. Once picked, AMO automatically groups that
    artist's songs by BOTH artist and genre (exact + broad), previews the result,
    and asks a single ``[y/N]`` confirmation.
    """
    all_artists = list_candidates(plan, "artist")
    if not all_artists:
        output_fn("No artists available to select.")
        return None

    songs_by_key = {song.canonical_key: song for song in songs}
    visible = all_artists
    filter_text = ""

    output_fn("=== Select Artist(s) (Read-Only) ===")
    output_fn(
        "Pick an artist and AMO will automatically separate their songs into "
        "artist, exact genre, and broad genre playlists."
    )

    while True:
        output_fn("")
        if filter_text:
            output_fn(f"Artists matching {filter_text!r} ({len(visible)}/{len(all_artists)}):")
        else:
            output_fn(f"Available artists ({len(visible)}):")

        if not visible:
            output_fn("  (No matching artists. Press Enter to show all.)")
        else:
            for idx, item in enumerate(visible, start=1):
                noun = "song" if item.track_count == 1 else "songs"
                weak_note = (
                    f", {item.weak_identity_count} weak ID" if item.weak_identity_count else ""
                )
                output_fn(f"  {idx:>3}. {item.label} ({item.track_count} {noun}{weak_note})")

        try:
            choice = input_fn(
                "\nEnter number(s) (e.g. 1 or 1,3), type a name to filter, or 'q' to quit: "
            ).strip()
        except (EOFError, KeyboardInterrupt):
            output_fn("\nCancelled; nothing saved.")
            return None

        if not choice:
            visible = all_artists
            filter_text = ""
            continue

        if choice.casefold() in {"q", "quit", "cancel", "exit"}:
            output_fn("Cancelled; nothing saved.")
            return None

        # Switch-case style: numbers pick immediately; exact name also picks immediately.
        picked_labels: list[str] = []
        indices = _parse_indices(choice, len(visible))
        if indices:
            picked_labels = [visible[idx - 1].label for idx in indices]
        else:
            exact_match = [
                c for c in all_artists if normalize_key(c.label) == normalize_key(choice)
            ]
            if exact_match:
                picked_labels = [exact_match[0].label]

        if picked_labels:
            draft = build_artist_and_genre_selection(plan, songs, picked_labels, confirmed=True)
            filtered, _ = filter_organization_plan(plan, draft)
            output_fn("\n=== Auto-Grouped Preview (Artist + Exact & Broad Genres) ===")
            output_fn(render_selection_preview(filtered, songs_by_key))
            try:
                confirm = input_fn("\nSave this selection locally? [y/N]: ").strip().casefold()
            except (EOFError, KeyboardInterrupt):
                output_fn("\nCancelled; nothing saved.")
                return None
            if confirm in {"y", "yes"}:
                return draft
            output_fn("Not saved. Pick again or enter 'q' to quit.")
            continue

        # Otherwise treat input as a quick name search filter.
        filter_text = choice
        visible = search_candidates(all_artists, filter_text)


def run_interactive_selection(
    plan: OrganizationPlan,
    songs: Sequence[Song],
    *,
    initial_selection: PlaylistSelection | None = None,
    input_fn: InputFn = input,
    output_fn: OutputFn = print,
) -> PlaylistSelection | None:
    """Run an interactive, searchable terminal selector for artists and genres.

    Returns a confirmed ``PlaylistSelection`` if the user explicitly confirms, or
    ``None`` if cancelled/aborted (never writes to Apple Music).
    """
    songs_by_key = {song.canonical_key: song for song in songs}
    selected: dict[SelectionCategory, dict[str, str]] = {
        "artist": {},
        "exact_genre": {},
        "broad_genre": {},
    }

    if initial_selection is not None:
        _preload_selection(
            selected["artist"], plan.artist_groups, initial_selection.selected_artists
        )
        _preload_selection(
            selected["exact_genre"],
            plan.exact_genre_groups,
            initial_selection.selected_exact_genres,
        )
        _preload_selection(
            selected["broad_genre"],
            plan.broad_genre_groups,
            initial_selection.selected_broad_genres,
        )

    category: SelectionCategory = "artist"
    search_query = ""

    output_fn("=== Apple Music Organizer — Interactive Playlist Selector (Read-Only) ===")
    output_fn("No playlists are created automatically. Select only what you want.")
    output_fn(
        "Commands: artists | exact | broad | search <text> | clear | "
        "toggle <n[,m]> | select <n[,m]> | deselect <n[,m]> | songs <n> | "
        "preview | clear-selection | confirm | cancel"
    )

    while True:
        all_candidates = list_candidates(plan, category)
        visible = search_candidates(all_candidates, search_query)
        total_selected = sum(len(bucket) for bucket in selected.values())

        output_fn("")
        filter_label = f" | filter={search_query!r}" if search_query else ""
        output_fn(
            f"[{_CATEGORY_LABELS[category]}{filter_label}] "
            f"showing {len(visible)}/{len(all_candidates)} | "
            f"selected total: {total_selected}"
        )

        if not visible:
            output_fn("  (No matching entries. Use 'clear' to reset search.)")
        else:
            for idx, item in enumerate(visible, start=1):
                mark = "x" if normalize_key(item.label) in selected[category] else " "
                weak_note = (
                    f", {item.weak_identity_count} weak ID" if item.weak_identity_count else ""
                )
                output_fn(
                    f"  {idx:>3}. [{mark}] {item.label} ({item.track_count} track(s){weak_note})"
                )

        try:
            raw_command = input_fn("amo-select> ").strip()
        except (EOFError, KeyboardInterrupt):
            output_fn("\nSelection cancelled; nothing saved.")
            return None

        if not raw_command:
            continue

        parts = raw_command.split(maxsplit=1)
        cmd = parts[0].casefold()
        arg = parts[1].strip() if len(parts) > 1 else ""

        if cmd in {"cancel", "quit", "exit"}:
            output_fn("Selection cancelled; nothing saved.")
            return None

        if cmd == "artists":
            category = "artist"
            search_query = ""
        elif cmd == "exact":
            category = "exact_genre"
            search_query = ""
        elif cmd == "broad":
            category = "broad_genre"
            search_query = ""
        elif cmd in {"search", "/"}:
            search_query = arg
        elif cmd == "clear":
            search_query = ""
        elif cmd == "clear-selection":
            for bucket in selected.values():
                bucket.clear()
            output_fn("Cleared all selected playlists.")
        elif cmd in {"toggle", "select", "deselect"}:
            indices = _parse_indices(arg, len(visible))
            if not indices:
                output_fn(f"Invalid item number(s): {arg!r}. Use e.g. '{cmd} 1' or '{cmd} 1,3'.")
                continue
            for idx in indices:
                item = visible[idx - 1]
                key = normalize_key(item.label)
                if cmd == "toggle":
                    if key in selected[category]:
                        del selected[category][key]
                    else:
                        selected[category][key] = item.label
                elif cmd == "select":
                    selected[category][key] = item.label
                else:
                    selected[category].pop(key, None)
        elif cmd == "songs":
            indices = _parse_indices(arg, len(visible))
            if len(indices) != 1:
                output_fn("Specify a single item number, e.g. 'songs 1'.")
                continue
            candidate = visible[indices[0] - 1]
            tracks = preview_candidate_songs(candidate, songs_by_key)
            output_fn(f"\nSongs in {candidate.playlist_name} ({len(tracks)}):")
            for song in tracks:
                warn = f" [{', '.join(song.metadata_warnings)}]" if song.metadata_warnings else ""
                output_fn(f"  - {song.title} — {song.artist_display}{warn}")
        elif cmd == "preview":
            draft = build_selection(
                selected_artists=list(selected["artist"].values()),
                selected_exact_genres=list(selected["exact_genre"].values()),
                selected_broad_genres=list(selected["broad_genre"].values()),
                confirmed=False,
            )
            filtered, _ = filter_organization_plan(plan, draft)
            output_fn("\n" + render_selection_preview(filtered, songs_by_key))
        elif cmd == "confirm":
            draft = build_selection(
                selected_artists=list(selected["artist"].values()),
                selected_exact_genres=list(selected["exact_genre"].values()),
                selected_broad_genres=list(selected["broad_genre"].values()),
                confirmed=True,
            )
            filtered, _ = filter_organization_plan(plan, draft)
            output_fn("\n=== Final Selection Preview (Read-Only) ===")
            output_fn(render_selection_preview(filtered, songs_by_key))
            if draft.total_selected == 0:
                output_fn("No playlists selected. Save aborted (select at least one or cancel).")
                continue
            try:
                answer = input_fn("Save this selection locally? [y/N]: ").strip().casefold()
            except (EOFError, KeyboardInterrupt):
                output_fn("\nConfirmation cancelled; nothing saved.")
                return None
            if answer in {"y", "yes"}:
                return draft
            output_fn("Selection not confirmed; you can keep editing or cancel.")
        else:
            output_fn(
                "Unknown command. Try: artists, exact, broad, search <text>, clear, "
                "toggle <n>, select <n>, deselect <n>, songs <n>, preview, confirm, cancel."
            )


def _proposals_for_category(
    plan: OrganizationPlan,
    category: SelectionCategory,
) -> tuple[PlaylistProposal, ...]:
    if category == "artist":
        return plan.artist_groups
    if category == "exact_genre":
        return plan.exact_genre_groups
    return plan.broad_genre_groups


def _dedupe_labels(labels: Sequence[str]) -> tuple[str, ...]:
    seen: dict[str, str] = {}
    for label in labels:
        cleaned = normalize_text(label)
        if not cleaned:
            continue
        key = normalize_key(cleaned)
        seen.setdefault(key, cleaned)
    return tuple(sorted(seen.values(), key=str.casefold))


def _filter_proposals(
    proposals: tuple[PlaylistProposal, ...],
    selected_labels: Sequence[str],
) -> tuple[tuple[PlaylistProposal, ...], tuple[str, ...]]:
    wanted = {
        normalize_key(label): normalize_text(label) for label in selected_labels if label.strip()
    }
    if not wanted:
        return (), ()

    kept: list[PlaylistProposal] = []
    matched_keys: set[str] = set()
    for proposal in proposals:
        key = normalize_key(proposal.label)
        if key in wanted:
            kept.append(proposal)
            matched_keys.add(key)

    missing = tuple(label for key, label in wanted.items() if key not in matched_keys)
    return tuple(kept), missing


def _resolve_canonical_labels(
    proposals: tuple[PlaylistProposal, ...],
    requested_names: Sequence[str],
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    by_key = {normalize_key(p.label): p.label for p in proposals}
    matched: list[str] = []
    missing: list[str] = []
    seen_missing: set[str] = set()

    for raw_name in requested_names:
        cleaned = normalize_text(raw_name)
        if not cleaned:
            continue
        key = normalize_key(cleaned)
        if key in by_key:
            matched.append(by_key[key])
        elif key not in seen_missing:
            seen_missing.add(key)
            missing.append(cleaned)

    return _dedupe_labels(matched), tuple(missing)


def _preload_selection(
    target: dict[str, str],
    proposals: tuple[PlaylistProposal, ...],
    labels: Sequence[str],
) -> None:
    by_key = {normalize_key(p.label): p.label for p in proposals}
    for label in labels:
        key = normalize_key(label)
        if key in by_key:
            target[key] = by_key[key]


def _parse_indices(raw: str, max_index: int) -> list[int]:
    if not raw.strip():
        return []
    tokens = [tok for tok in _INDEX_SPLIT_RE.split(raw.strip()) if tok]
    indices: list[int] = []
    seen: set[int] = set()
    for tok in tokens:
        if not tok.isdigit():
            return []
        val = int(tok)
        if not (1 <= val <= max_index):
            return []
        if val not in seen:
            seen.add(val)
            indices.append(val)
    return indices
