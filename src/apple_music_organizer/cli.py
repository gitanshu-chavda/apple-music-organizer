"""Command-line interface for Apple Music Favourite Songs Organizer."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from apple_music_organizer import __version__
from apple_music_organizer.browser.session import BrowserDependencyError, BrowserSession
from apple_music_organizer.config import AppConfig, load_config
from apple_music_organizer.extraction.dom_probe import (
    probe_page,
    render_feasibility_markdown,
    write_feasibility_report,
)
from apple_music_organizer.extraction.genre_enricher import enrich_songs_with_genres
from apple_music_organizer.extraction.library_extractor import (
    ExtractionError,
    SourceVerificationError,
    extract_collection,
)
from apple_music_organizer.playlists.playlist_creator import (
    PlaylistSyncError,
    apply_sync_plan,
    build_sync_plan,
    render_sync_plan,
    write_sync_report_csv,
)
from apple_music_organizer.playlists.preview import (
    build_organization_plan,
    render_dry_run_summary,
    write_group_outputs,
    write_preview_outputs,
)
from apple_music_organizer.playlists.selection import (
    build_artist_and_genre_selection,
    filter_organization_plan,
    render_selection_preview,
    resolve_selection_from_names,
    run_interactive_selection,
    run_simple_artist_selection,
)
from apple_music_organizer.processing.genre_mapping import load_genre_mapping
from apple_music_organizer.storage.json_store import (
    load_album_cache,
    load_collection_export,
    load_playlist_selection,
    save_album_cache,
    save_collection_export,
    save_playlist_selection,
)
from apple_music_organizer.storage.manifest import load_sync_manifest


def build_parser() -> argparse.ArgumentParser:
    """Construct the top-level CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="amo",
        description=(
            "Apple Music Favourite Songs Organizer (Phases 0-3: read-only extraction, "
            "grouping, and dry-run preview). Never asks for passwords, 2FA codes, cookies, "
            "or private API tokens."
        ),
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Optional project root directory (defaults to current working directory).",
    )
    parser.add_argument(
        "--browser",
        choices=("chromium", "chrome", "msedge"),
        default="chromium",
        help=(
            "Browser engine for visible sessions. Use 'chrome' or 'msedge' for Widevine DRM "
            "support on Apple Music Web Player (default: chromium)."
        ),
    )
    parser.add_argument(
        "--storefront",
        type=str,
        default=None,
        help=(
            "Optional Apple Music storefront country code (e.g. 'in', 'us', 'gb') to avoid "
            "opening the wrong region's read-only/preview library view."
        ),
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    connect_parser = subparsers.add_parser(
        "connect",
        help="Open Apple Music in a visible browser, wait for manual sign-in, and probe DOM.",
    )
    connect_parser.add_argument(
        "--sample-size",
        type=int,
        default=5,
        help="Number of sample items to capture per candidate selector (default: 5).",
    )
    connect_parser.add_argument(
        "--write-report",
        action="store_true",
        help="Write the read-only probe result to reports/feasibility.md.",
    )
    connect_parser.add_argument(
        "--no-prompt",
        action="store_true",
        help="Run the probe immediately without waiting for Enter (non-interactive runs).",
    )

    extract_parser = subparsers.add_parser(
        "extract",
        help="Read-only extraction of Favourite Songs into local gitignored JSON.",
    )
    extract_parser.add_argument(
        "--source-url",
        type=str,
        default=None,
        help="Optional direct Favourite Songs playlist URL to open first.",
    )
    extract_parser.add_argument(
        "--fetch-genres",
        action="store_true",
        help="Run optional second pass fetching album-page genres (cached by album ID).",
    )
    extract_parser.add_argument(
        "--max-albums",
        type=int,
        default=None,
        help="Optional cap on newly fetched albums during --fetch-genres.",
    )
    extract_parser.add_argument(
        "--settle-ms",
        type=int,
        default=1500,
        help="Milliseconds to wait after each incremental scroll step (default: 1500).",
    )
    extract_parser.add_argument(
        "--stable-checks",
        type=int,
        default=4,
        help="Consecutive stable bottom checks required before stopping (3-5, default: 4).",
    )
    extract_parser.add_argument(
        "--no-prompt",
        action="store_true",
        help="Start extraction immediately after tracklist renders without waiting for Enter.",
    )
    extract_parser.add_argument(
        "--reuse-favorites",
        action="store_true",
        help="Skip scrolling and enrich existing data/favorites.json (requires --fetch-genres).",
    )

    group_parser = subparsers.add_parser(
        "group",
        help="Group extracted JSON data by credited artist, exact genre, and broad genre.",
    )
    group_parser.add_argument(
        "--input",
        type=Path,
        default=None,
        help="Optional normalized favorites JSON path (default: data/normalized_favorites.json).",
    )
    group_parser.add_argument(
        "--mapping",
        type=Path,
        default=None,
        help="Optional broad genre mapping JSON path (default: config/genre_mapping.json).",
    )

    select_parser = subparsers.add_parser(
        "select",
        help="Interactively search and choose which artist/genre playlists to propose.",
    )
    select_parser.add_argument(
        "--input",
        type=Path,
        default=None,
        help="Optional normalized favorites JSON path (default: data/normalized_favorites.json).",
    )
    select_parser.add_argument(
        "--mapping",
        type=Path,
        default=None,
        help="Optional broad genre mapping JSON path (default: config/genre_mapping.json).",
    )
    select_parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional selection JSON path (default: data/playlist_selection.json).",
    )
    select_parser.add_argument(
        "--artist",
        action="append",
        default=[],
        help="Select an artist explicitly (repeatable; skips interactive prompt with --confirm).",
    )
    select_parser.add_argument(
        "--exact-genre",
        action="append",
        default=[],
        help="Select an exact genre explicitly (repeatable).",
    )
    select_parser.add_argument(
        "--broad-genre",
        action="append",
        default=[],
        help="Select a broad genre explicitly (repeatable).",
    )
    select_parser.add_argument(
        "--confirm",
        action="store_true",
        help="Explicitly confirm non-interactive --artist/--exact-genre/--broad-genre selections.",
    )
    select_parser.add_argument(
        "--advanced",
        action="store_true",
        help="Use full multi-command selector instead of the simple numbered artist menu.",
    )

    preview_parser = subparsers.add_parser(
        "preview",
        help="Generate read-only dry-run reports (pass --selection to filter to user choices).",
    )
    preview_parser.add_argument(
        "--input",
        type=Path,
        default=None,
        help="Optional normalized favorites JSON path (default: data/normalized_favorites.json).",
    )
    preview_parser.add_argument(
        "--mapping",
        type=Path,
        default=None,
        help="Optional broad genre mapping JSON path (default: config/genre_mapping.json).",
    )
    preview_parser.add_argument(
        "--selection",
        type=Path,
        default=None,
        help="Optional user selection JSON (filters preview strictly to selected playlists).",
    )

    demo_parser = subparsers.add_parser(
        "demo",
        help="Run offline grouping and dry-run preview against synthetic sample data.",
    )
    demo_parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Optional directory to write synthetic demo JSON/CSV/Markdown outputs.",
    )

    sync_parser = subparsers.add_parser(
        "sync",
        help="Dry-run or create/update selected AMO-owned playlists (requires --apply + confirm).",
    )
    sync_parser.add_argument(
        "--input",
        type=Path,
        default=None,
        help="Optional normalized favorites JSON path (default: data/normalized_favorites.json).",
    )
    sync_parser.add_argument(
        "--mapping",
        type=Path,
        default=None,
        help="Optional broad genre mapping JSON path (default: config/genre_mapping.json).",
    )
    sync_parser.add_argument(
        "--selection",
        type=Path,
        default=None,
        help="Optional user selection JSON path (default: data/playlist_selection.json).",
    )
    sync_parser.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help="Optional ownership manifest JSON path (default: data/sync_manifest.json).",
    )
    sync_parser.add_argument(
        "--source-url",
        type=str,
        default=None,
        help="Optional direct Favourite Songs URL (uses export source_url if omitted).",
    )
    sync_parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually create/update selected AMO-owned playlists after interactive confirmation.",
    )
    sync_parser.add_argument(
        "--remove-stale",
        action="store_true",
        help="Reserved for opt-in stale track removal in Phase 5 (not implemented yet).",
    )

    subparsers.add_parser("version", help="Print the installed AMO version.")

    return parser


def _run_connect(
    config: AppConfig, *, sample_size: int, write_report: bool, no_prompt: bool
) -> int:
    if sample_size < 1:
        print("Error: --sample-size must be >= 1.", file=sys.stderr)
        return 2

    print("Opening official Apple Music web player in a visible Chromium window...")
    print("Safety reminder: sign in manually in the browser. Do NOT paste credentials here.")

    session = BrowserSession(config, headless=False)
    try:
        with session.open_page() as page:
            if not no_prompt:
                print(
                    "\n1. Sign in manually to your Apple Account if prompted.\n"
                    "2. Navigate to your Favourite Songs collection.\n"
                    "3. Confirm tracks are visible on screen.\n"
                )
                input("Press Enter here to run the read-only DOM feasibility probe... ")

            report = probe_page(page, sample_size=sample_size)
    except BrowserDependencyError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except EOFError:
        print("Error: interactive input ended before running the probe.", file=sys.stderr)
        return 1

    if write_report:
        out_path = write_feasibility_report(config.feasibility_report_path, report)
        print(f"Read-only feasibility report saved to: {out_path}")
    else:
        print(render_feasibility_markdown(report))

    return 0


def _run_extract(
    config: AppConfig,
    *,
    source_url: str | None,
    fetch_genres: bool,
    max_albums: int | None,
    settle_ms: int,
    stable_checks: int,
    no_prompt: bool,
    reuse_favorites: bool,
) -> int:
    if not (3 <= stable_checks <= 5):
        print("Error: --stable-checks must be between 3 and 5.", file=sys.stderr)
        return 2
    if max_albums is not None and max_albums < 0:
        print("Error: --max-albums must be >= 0.", file=sys.stderr)
        return 2
    if reuse_favorites and not fetch_genres:
        print("Error: --reuse-favorites requires --fetch-genres.", file=sys.stderr)
        return 2
    if reuse_favorites and not config.favorites_raw_path.exists():
        print(
            f"Error: {config.favorites_raw_path} not found. Run 'amo extract' first.",
            file=sys.stderr,
        )
        return 2

    print("Opening official Apple Music web player in a visible Chromium window (read-only)...")
    print("Safety reminder: sign in manually in the browser. No playlists will be modified.")

    session = BrowserSession(config, headless=False)
    try:
        with session.open_page(start_url=source_url) as page:
            if reuse_favorites:
                # Prefer normalized_favorites.json if it already holds partial album resolutions
                # for the same collection size so resumed genre passes skip completed 2-hop lookups.
                raw_export = load_collection_export(config.favorites_raw_path)
                if config.favorites_normalized_path.exists():
                    prev_norm = load_collection_export(config.favorites_normalized_path)
                    if len(prev_norm.songs) == len(raw_export.songs):
                        raw_export = prev_norm
            else:
                if not no_prompt:
                    print(
                        "\n1. Sign in manually if prompted.\n"
                        "2. Click 'Favourite Songs' in the left sidebar (under Library).\n"
                        "3. Wait until the song rows are visible on screen.\n"
                    )
                    while True:
                        answer = input(
                            "Press Enter here to start read-only extraction (or 'q' to quit)... "
                        ).strip()
                        if answer.casefold() in {"q", "quit"}:
                            print("Cancelled before extraction.")
                            return 1
                        try:
                            raw_export = extract_collection(
                                page,
                                settle_ms=settle_ms,
                                stable_checks_required=stable_checks,
                            )
                            break
                        except SourceVerificationError as exc:
                            print(f"\nNot ready yet: {exc}")
                            print(
                                "Keep this browser window open, finish navigating, and try again.\n"
                            )
                else:
                    # Wait briefly for SPA hydration before non-interactive extraction.
                    page.locator("[data-testid='track-list-item']").first.wait_for(
                        state="attached",
                        timeout=config.navigation_timeout_ms,
                    )
                    page.wait_for_timeout(1500)
                    raw_export = extract_collection(
                        page,
                        settle_ms=settle_ms,
                        stable_checks_required=stable_checks,
                    )
                save_collection_export(config.favorites_raw_path, raw_export)

            final_export = raw_export
            albums_fetched = 0
            if fetch_genres:
                cache = load_album_cache(config.album_cache_path)
                try:
                    final_export, albums_fetched = enrich_songs_with_genres(
                        page.context,
                        raw_export,
                        cache,
                        max_albums=max_albums,
                        page_timeout_ms=config.navigation_timeout_ms,
                        progress_callback=lambda idx, total, msg: print(
                            f"  [{idx}/{total}] {msg}", flush=True
                        ),
                        checkpoint_callback=lambda: save_album_cache(
                            config.album_cache_path, cache
                        ),
                    )
                finally:
                    # Persist fetched cache entries even if interrupted partway.
                    save_album_cache(config.album_cache_path, cache)

            save_collection_export(config.favorites_normalized_path, final_export)
    except BrowserDependencyError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except (SourceVerificationError, ExtractionError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except EOFError:
        print("Error: interactive input ended before extraction started.", file=sys.stderr)
        return 1

    stats = final_export.stats
    print(f"\nSaved raw export:        {config.favorites_raw_path}")
    print(f"Saved normalized export: {config.favorites_normalized_path}")
    print(f"Unique tracks:           {stats.unique_track_count}")
    print(f"Duplicate sightings:     {stats.duplicate_sightings}")
    print(f"Weak identities:         {stats.weak_identity_count}")
    print(f"Ambiguous artists:       {stats.ambiguous_artist_count}")
    print(f"Missing album links:     {stats.missing_album_link_count}")
    if fetch_genres:
        print(f"Albums newly fetched:    {albums_fetched}")
        print(f"Album cache file:        {config.album_cache_path}")
    print("Note: Apple Music does not display a total count for independent verification.")
    return 0


def _run_group(
    config: AppConfig,
    *,
    input_path: Path | None,
    mapping_path: Path | None,
) -> int:
    source_file = input_path or config.favorites_normalized_path
    map_file = mapping_path or config.genre_mapping_path
    if not source_file.exists():
        print(
            f"Error: input file not found: {source_file}\n"
            "Run 'amo extract' first, or run 'amo demo' to inspect synthetic sample data.",
            file=sys.stderr,
        )
        return 2
    if not map_file.exists():
        print(f"Error: genre mapping file not found: {map_file}", file=sys.stderr)
        return 2

    export = load_collection_export(source_file)
    mapping = load_genre_mapping(map_file)
    plan = build_organization_plan(
        export.songs,
        mapping,
        source_track_count=export.stats.unique_track_count or len(export.songs),
    )
    outputs = write_group_outputs(plan, config=config)

    print(f"Grouped {plan.source_track_count} track(s) (read-only):")
    print(f"  Artist groups:      {len(plan.artist_groups)} -> {outputs['artist_groups']}")
    print(
        f"  Exact genre groups: {len(plan.exact_genre_groups)} -> {outputs['exact_genre_groups']}"
    )
    print(
        f"  Broad genre groups: {len(plan.broad_genre_groups)} -> {outputs['broad_genre_groups']}"
    )
    print(f"  Unmapped genres:    {len(plan.unmapped_genres)} -> {outputs['unmapped_genres']}")
    return 0


def _run_select(
    config: AppConfig,
    *,
    input_path: Path | None,
    mapping_path: Path | None,
    output_path: Path | None,
    artists: Sequence[str],
    exact_genres: Sequence[str],
    broad_genres: Sequence[str],
    confirm_flag: bool,
    advanced: bool,
) -> int:
    source_file = input_path or config.favorites_normalized_path
    map_file = mapping_path or config.genre_mapping_path
    selection_file = output_path or config.playlist_selection_path

    if not source_file.exists():
        print(
            f"Error: input file not found: {source_file}\n"
            "Run 'amo extract' first, or pass --input fixtures/synthetic/sample_favorites.json.",
            file=sys.stderr,
        )
        return 2
    if not map_file.exists():
        print(f"Error: genre mapping file not found: {map_file}", file=sys.stderr)
        return 2

    export = load_collection_export(source_file)
    mapping = load_genre_mapping(map_file)
    plan = build_organization_plan(
        export.songs,
        mapping,
        source_track_count=export.stats.unique_track_count or len(export.songs),
    )
    songs_by_key = {song.canonical_key: song for song in export.songs}

    has_cli_flags = bool(artists or exact_genres or broad_genres)
    if has_cli_flags:
        if artists and not exact_genres and not broad_genres:
            base_selection, missing = resolve_selection_from_names(
                plan, artist_names=artists, confirmed=confirm_flag
            )
            selection = build_artist_and_genre_selection(
                plan,
                export.songs,
                base_selection.selected_artists,
                confirmed=confirm_flag,
            )
        else:
            selection, missing = resolve_selection_from_names(
                plan,
                artist_names=artists,
                exact_genre_names=exact_genres,
                broad_genre_names=broad_genres,
                confirmed=confirm_flag,
            )
        missing_any = any(missing.values())
        if missing_any:
            for category, labels in missing.items():
                if labels:
                    print(
                        f"Warning: {category} not found in extracted data: {', '.join(labels)}",
                        file=sys.stderr,
                    )
        filtered_plan, _ = filter_organization_plan(plan, selection)
        print(render_selection_preview(filtered_plan, songs_by_key))
        if not confirm_flag:
            print(
                "\nSelection not saved. Pass --confirm to save explicitly, "
                "or omit flags to use the interactive selector.",
                file=sys.stderr,
            )
            return 2
        if selection.total_selected == 0:
            print("Error: no matching playlists selected; nothing saved.", file=sys.stderr)
            return 2
        saved = save_playlist_selection(selection_file, selection)
        print(f"\nSaved confirmed selection ({selection.total_selected} playlist(s)) to: {saved}")
        return 0

    if advanced:
        existing = load_playlist_selection(selection_file) if selection_file.exists() else None
        chosen = run_interactive_selection(plan, export.songs, initial_selection=existing)
    else:
        chosen = run_simple_artist_selection(plan, export.songs)
    if chosen is None:
        return 1
    saved = save_playlist_selection(selection_file, chosen)
    print(f"\nSaved confirmed selection ({chosen.total_selected} playlist(s)) to: {saved}")
    return 0


def _run_preview(
    config: AppConfig,
    *,
    input_path: Path | None,
    mapping_path: Path | None,
    selection_path: Path | None,
) -> int:
    source_file = input_path or config.favorites_normalized_path
    map_file = mapping_path or config.genre_mapping_path
    if not source_file.exists():
        print(
            f"Error: input file not found: {source_file}\n"
            "Run 'amo extract' first, or run 'amo demo' to inspect synthetic sample data.",
            file=sys.stderr,
        )
        return 2
    if not map_file.exists():
        print(f"Error: genre mapping file not found: {map_file}", file=sys.stderr)
        return 2

    export = load_collection_export(source_file)
    mapping = load_genre_mapping(map_file)
    plan = build_organization_plan(
        export.songs,
        mapping,
        source_track_count=export.stats.unique_track_count or len(export.songs),
    )

    selection_applied = False
    if selection_path is not None:
        if not selection_path.exists():
            print(f"Error: selection file not found: {selection_path}", file=sys.stderr)
            return 2
        selection = load_playlist_selection(selection_path)
        plan, missing = filter_organization_plan(plan, selection)
        selection_applied = True
        for category, labels in missing.items():
            if labels:
                print(
                    f"Warning: previously selected {category} not found in current data: "
                    f"{', '.join(labels)}",
                    file=sys.stderr,
                )

    outputs = write_preview_outputs(
        plan,
        config=config,
        stats=export.stats,
        selection_applied=selection_applied,
    )
    print(
        render_dry_run_summary(
            plan,
            stats=export.stats,
            selection_applied=selection_applied,
        )
    )
    print("\nWritten read-only outputs:")
    for key, path in outputs.items():
        print(f"  - {key}: {path}")
    return 0


def _run_demo(config: AppConfig, *, output_dir: Path | None) -> int:
    export = load_collection_export(config.synthetic_favorites_path)
    mapping = load_genre_mapping(config.genre_mapping_path)
    plan = build_organization_plan(
        export.songs,
        mapping,
        source_track_count=export.stats.unique_track_count or len(export.songs),
    )
    summary = render_dry_run_summary(plan, stats=export.stats)
    print(summary)

    if output_dir is not None:
        demo_config = AppConfig(project_root=output_dir.resolve())
        outputs = write_preview_outputs(plan, config=demo_config, stats=export.stats)
        print("\nWritten synthetic demo outputs:")
        for key, path in outputs.items():
            print(f"  - {key}: {path}")
    return 0


def _run_sync(
    config: AppConfig,
    *,
    input_path: Path | None,
    mapping_path: Path | None,
    selection_path: Path | None,
    manifest_path: Path | None,
    source_url: str | None,
    apply_changes: bool,
    remove_stale: bool,
) -> int:
    if remove_stale:
        print(
            "Error: --remove-stale is part of Phase 5 and is not implemented yet. "
            "Run Phase 4 additions only without --remove-stale.",
            file=sys.stderr,
        )
        return 2

    source_file = input_path or config.favorites_normalized_path
    map_file = mapping_path or config.genre_mapping_path
    sel_file = selection_path or config.playlist_selection_path
    man_file = manifest_path or config.sync_manifest_path

    if not source_file.exists():
        print(
            f"Error: input file not found: {source_file}. Run 'amo extract' first.", file=sys.stderr
        )
        return 2
    if not map_file.exists():
        print(f"Error: genre mapping file not found: {map_file}", file=sys.stderr)
        return 2
    if not sel_file.exists():
        print(
            f"Error: selection file not found: {sel_file}\n"
            "AMO never auto-creates playlists. Run 'amo select' first to choose artists/genres.",
            file=sys.stderr,
        )
        return 2

    selection = load_playlist_selection(sel_file)
    if not selection.confirmed or selection.total_selected == 0:
        print(
            "Error: selection file is empty or unconfirmed. Run 'amo select' and confirm first.",
            file=sys.stderr,
        )
        return 2

    export = load_collection_export(source_file)
    mapping = load_genre_mapping(map_file)
    full_plan = build_organization_plan(
        export.songs,
        mapping,
        source_track_count=export.stats.unique_track_count or len(export.songs),
    )
    selected_plan, missing_selected = filter_organization_plan(full_plan, selection)
    for category, labels in missing_selected.items():
        if labels:
            print(
                f"Warning: previously selected {category} not found in data: {', '.join(labels)}",
                file=sys.stderr,
            )

    manifest = load_sync_manifest(man_file)
    songs_by_key = {song.canonical_key: song for song in export.songs}
    sync_plan = build_sync_plan(selected_plan, songs_by_key, manifest)
    print(render_sync_plan(sync_plan))

    if not apply_changes:
        print(
            "Dry-run only: no Apple Music playlists were modified.\n"
            "To create/update the playlists above, re-run with '--apply' "
            "(recommended: amo --browser chrome --storefront in sync --apply)."
        )
        return 0

    if not sync_plan.mutating_actions:
        print("Nothing to create or add; all selected AMO-owned playlists are up to date.")
        return 0

    favourites_url = source_url or export.source_url or config.effective_start_url
    try:
        answer = (
            input(
                f"Apply {len(sync_plan.mutating_actions)} playlist action(s) "
                f"({sync_plan.total_tracks_to_add} track addition(s)) in Apple Music? [y/N]: "
            )
            .strip()
            .casefold()
        )
    except (EOFError, KeyboardInterrupt):
        print("\nCancelled; no playlists modified.")
        return 1

    if answer not in {"y", "yes"}:
        print("Cancelled; no playlists modified.")
        return 1

    session = BrowserSession(config, headless=False)
    try:
        with session.open_page(start_url=favourites_url) as page:
            page.locator("[data-testid='track-list-item']").first.wait_for(
                state="attached",
                timeout=config.navigation_timeout_ms,
            )
            page.wait_for_timeout(1500)
            _updated_manifest, results = apply_sync_plan(
                page,
                sync_plan,
                manifest,
                manifest_path=man_file,
                favourites_url=favourites_url,
                progress_callback=lambda msg: print(msg, flush=True),
            )
    except BrowserDependencyError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except PlaylistSyncError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    report_path = write_sync_report_csv(config.sync_report_csv_path, results)
    ok_count = sum(1 for r in results if r.status == "success")
    partial_count = sum(1 for r in results if r.status == "partial")
    failed_count = sum(1 for r in results if r.status == "failed")
    skipped_count = sum(1 for r in results if r.status == "skipped")
    print(
        f"\nSync complete: success={ok_count}, partial={partial_count}, "
        f"failed={failed_count}, skipped={skipped_count}"
    )
    print(f"Manifest saved: {man_file}")
    print(f"Sync report:    {report_path}")
    return 0 if failed_count == 0 else 1


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point returning a POSIX-style exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    channel = None if args.browser == "chromium" else args.browser
    config = load_config(args.root, browser_channel=channel, storefront=args.storefront)

    if args.command == "version":
        print(f"apple-music-organizer {__version__}")
        return 0

    if args.command == "connect":
        return _run_connect(
            config,
            sample_size=args.sample_size,
            write_report=args.write_report,
            no_prompt=args.no_prompt,
        )

    if args.command == "extract":
        return _run_extract(
            config,
            source_url=args.source_url,
            fetch_genres=args.fetch_genres,
            max_albums=args.max_albums,
            settle_ms=args.settle_ms,
            stable_checks=args.stable_checks,
            no_prompt=args.no_prompt,
            reuse_favorites=args.reuse_favorites,
        )

    if args.command == "group":
        return _run_group(config, input_path=args.input, mapping_path=args.mapping)

    if args.command == "select":
        return _run_select(
            config,
            input_path=args.input,
            mapping_path=args.mapping,
            output_path=args.output,
            artists=args.artist,
            exact_genres=args.exact_genre,
            broad_genres=args.broad_genre,
            confirm_flag=args.confirm,
            advanced=args.advanced,
        )

    if args.command == "preview":
        return _run_preview(
            config,
            input_path=args.input,
            mapping_path=args.mapping,
            selection_path=args.selection,
        )

    if args.command == "demo":
        return _run_demo(config, output_dir=args.output_dir)

    if args.command == "sync":
        return _run_sync(
            config,
            input_path=args.input,
            mapping_path=args.mapping,
            selection_path=args.selection,
            manifest_path=args.manifest,
            source_url=args.source_url,
            apply_changes=args.apply,
            remove_stale=args.remove_stale,
        )

    print(f"Unknown command: {args.command}", file=sys.stderr)
    return 2
