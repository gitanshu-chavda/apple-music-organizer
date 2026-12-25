"""Read-only organization preview, user selection, and disabled playlist-sync interface."""

from apple_music_organizer.playlists.playlist_creator import (
    PlaylistSyncError,
    SyncAction,
    SyncActionResult,
    SyncPlan,
    apply_sync_plan,
    build_sync_plan,
    render_sync_plan,
    write_sync_report_csv,
)
from apple_music_organizer.playlists.preview import (
    build_organization_plan,
    format_playlist_name,
    render_dry_run_summary,
    write_group_outputs,
    write_preview_outputs,
)
from apple_music_organizer.playlists.selection import (
    build_artist_and_genre_selection,
    build_selection,
    filter_organization_plan,
    list_candidates,
    preview_candidate_songs,
    render_selection_preview,
    resolve_selection_from_names,
    run_interactive_selection,
    run_simple_artist_selection,
    search_candidates,
)
from apple_music_organizer.playlists.sync_interface import (
    DisabledPlaylistManager,
    PlaylistManager,
    PlaylistMutationDisabledError,
)

__all__ = [
    "DisabledPlaylistManager",
    "PlaylistManager",
    "PlaylistMutationDisabledError",
    "PlaylistSyncError",
    "SyncAction",
    "SyncActionResult",
    "SyncPlan",
    "apply_sync_plan",
    "build_artist_and_genre_selection",
    "build_organization_plan",
    "build_selection",
    "build_sync_plan",
    "filter_organization_plan",
    "format_playlist_name",
    "list_candidates",
    "preview_candidate_songs",
    "render_dry_run_summary",
    "render_selection_preview",
    "render_sync_plan",
    "resolve_selection_from_names",
    "run_interactive_selection",
    "run_simple_artist_selection",
    "search_candidates",
    "write_group_outputs",
    "write_preview_outputs",
    "write_sync_report_csv",
]
