"""Typed models for explicit user-selected artist and genre playlists."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from apple_music_organizer.models.song import SCHEMA_VERSION

SelectionCategory = Literal["artist", "exact_genre", "broad_genre"]


@dataclass(frozen=True, slots=True)
class SelectionCandidate:
    """Selectable artist or genre playlist entry shown in the interactive selector."""

    category: SelectionCategory
    label: str
    playlist_name: str
    track_count: int
    weak_identity_count: int
    track_keys: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PlaylistSelection:
    """Persisted record of playlists explicitly chosen and confirmed by the user.

    Invariant: Only artists and genres listed here are eligible for creation in a
    selected dry-run preview or any future write operation.
    """

    schema_version: str
    updated_at_utc: str
    confirmed: bool
    selected_artists: tuple[str, ...]
    selected_exact_genres: tuple[str, ...]
    selected_broad_genres: tuple[str, ...]

    @property
    def total_selected(self) -> int:
        """Total number of selected playlists across all three categories."""
        return (
            len(self.selected_artists)
            + len(self.selected_exact_genres)
            + len(self.selected_broad_genres)
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "updated_at_utc": self.updated_at_utc,
            "confirmed": self.confirmed,
            "selected_artists": list(self.selected_artists),
            "selected_exact_genres": list(self.selected_exact_genres),
            "selected_broad_genres": list(self.selected_broad_genres),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PlaylistSelection:
        return cls(
            schema_version=str(data.get("schema_version", SCHEMA_VERSION)),
            updated_at_utc=str(data.get("updated_at_utc", "")),
            confirmed=bool(data.get("confirmed", False)),
            selected_artists=tuple(str(item) for item in data.get("selected_artists", ())),
            selected_exact_genres=tuple(
                str(item) for item in data.get("selected_exact_genres", ())
            ),
            selected_broad_genres=tuple(
                str(item) for item in data.get("selected_broad_genres", ())
            ),
        )
