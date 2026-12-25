"""Future playlist mutation boundary (explicitly disabled after Phase 0).

Phase 0 found that ``New Playlist`` and ``Add to Playlist`` were not exposed in the
inspected Apple Music Web Player session. This module defines the interface for a
future manifest-gated implementation without pretending mutations work today.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol


class PlaylistMutationDisabledError(RuntimeError):
    """Raised when any playlist mutation is attempted while mutations remain disabled."""


class PlaylistManager(Protocol):
    """Contract for future manifest-verified playlist creation and sync."""

    def create_playlist(self, name: str) -> str:
        """Create a new AMO-owned playlist and return its stable playlist ID."""
        ...

    def add_tracks(self, playlist_id: str, track_ids: Sequence[str]) -> int:
        """Add tracks to a manifest-verified playlist; return count added."""
        ...

    def remove_tracks(self, playlist_id: str, track_ids: Sequence[str]) -> int:
        """Remove stale tracks from a manifest-verified playlist; return count removed."""
        ...


class DisabledPlaylistManager:
    """Safety-first stub refusing all playlist writes until UI support is verified."""

    REASON = (
        "Playlist mutations are disabled. Phase 0 verified that 'New Playlist' and "
        "'Add to Playlist' controls were not exposed in the inspected Apple Music Web "
        "Player session. Resolve account/UI availability and approve a one-song test "
        "before implementing Phases 4-5."
    )

    def create_playlist(self, name: str) -> str:
        raise PlaylistMutationDisabledError(f"Cannot create playlist {name!r}. {self.REASON}")

    def add_tracks(self, playlist_id: str, track_ids: Sequence[str]) -> int:
        raise PlaylistMutationDisabledError(
            f"Cannot add {len(track_ids)} track(s) to {playlist_id!r}. {self.REASON}"
        )

    def remove_tracks(self, playlist_id: str, track_ids: Sequence[str]) -> int:
        raise PlaylistMutationDisabledError(
            f"Cannot remove {len(track_ids)} track(s) from {playlist_id!r}. {self.REASON}"
        )
