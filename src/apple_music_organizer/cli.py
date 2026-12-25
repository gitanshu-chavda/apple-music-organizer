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

_UNIMPLEMENTED_PHASE_NOTES: dict[str, str] = {
    "extract": (
        "Phase 1 (read-only extraction) is gated on completing the Phase 0 feasibility check."
    ),
    "group": "Phase 2 (normalization and genre grouping) has not been implemented yet.",
    "preview": "Phase 3 (dry-run preview) has not been implemented yet.",
    "sync": (
        "Phases 4-5 (playlist creation and sync) are gated on Phase 0 feasibility verification."
    ),
}


def build_parser() -> argparse.ArgumentParser:
    """Construct the top-level CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="amo",
        description=(
            "Apple Music Favourite Songs Organizer (Phase 0: read-only feasibility probe). "
            "Never asks for passwords, 2FA codes, cookies, or private API tokens."
        ),
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Optional project root directory (defaults to current working directory).",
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

    subparsers.add_parser("version", help="Print the installed AMO version.")

    for cmd_name, help_text in (
        ("extract", "Extract Favourite Songs (planned: Phase 1)."),
        ("group", "Group extracted songs by artist and genre (planned: Phase 2)."),
        ("preview", "Preview proposed playlists and changes (planned: Phase 3)."),
        ("sync", "Synchronize AMO-owned playlists (planned: Phases 4-5)."),
    ):
        planned = subparsers.add_parser(cmd_name, help=help_text)
        planned.add_argument(
            "--apply",
            action="store_true",
            help="Reserved for explicit mutation confirmation in Phases 4-5.",
        )
        planned.add_argument(
            "--remove-stale",
            action="store_true",
            help="Reserved for opt-in stale track removal in Phase 5.",
        )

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


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point returning a POSIX-style exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    config = load_config(args.root)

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

    note = _UNIMPLEMENTED_PHASE_NOTES.get(args.command, "Command is not implemented yet.")
    print(f"'{args.command}' is not implemented yet.\n{note}", file=sys.stderr)
    return 2
