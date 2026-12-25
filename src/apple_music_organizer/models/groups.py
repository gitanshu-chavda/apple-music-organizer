"""Typed models for grouped playlists, unmapped genres, and dry-run plans."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

PlaylistCategory = Literal["artist", "exact_genre", "broad_genre"]


@dataclass(frozen=True, slots=True)
class PlaylistProposal:
    """Read-only proposed playlist derived from Favourite Songs metadata."""

    name: str
    category: PlaylistCategory
    label: str
    track_keys: tuple[str, ...]
    weak_identity_count: int

    @property
    def track_count(self) -> int:
        return len(self.track_keys)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "category": self.category,
            "label": self.label,
            "track_count": self.track_count,
            "weak_identity_count": self.weak_identity_count,
            "track_keys": list(self.track_keys),
        }


@dataclass(frozen=True, slots=True)
class UnmappedGenreEntry:
    """Exact genre present in extracted metadata with no broad mapping rule."""

    genre: str
    normalized_genre: str
    track_count: int


@dataclass(frozen=True, slots=True)
class OrganizationPlan:
    """Complete dry-run organization plan produced without mutating Apple Music."""

    schema_version: str
    generated_at_utc: str
    source_track_count: int
    artist_groups: tuple[PlaylistProposal, ...]
    exact_genre_groups: tuple[PlaylistProposal, ...]
    broad_genre_groups: tuple[PlaylistProposal, ...]
    unmapped_genres: tuple[UnmappedGenreEntry, ...]
    missing_genre_keys: tuple[str, ...]
    weak_identity_keys: tuple[str, ...]
    ambiguous_artist_keys: tuple[str, ...]
    unresolved_records: tuple[dict[str, Any], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "generated_at_utc": self.generated_at_utc,
            "source_track_count": self.source_track_count,
            "artist_count": len(self.artist_groups),
            "exact_genre_count": len(self.exact_genre_groups),
            "broad_genre_count": len(self.broad_genre_groups),
            "missing_genre_count": len(self.missing_genre_keys),
            "weak_identity_count": len(self.weak_identity_keys),
            "ambiguous_artist_count": len(self.ambiguous_artist_keys),
            "artist_groups": [p.to_dict() for p in self.artist_groups],
            "exact_genre_groups": [p.to_dict() for p in self.exact_genre_groups],
            "broad_genre_groups": [p.to_dict() for p in self.broad_genre_groups],
            "unmapped_genres": [
                {
                    "genre": entry.genre,
                    "normalized_genre": entry.normalized_genre,
                    "track_count": entry.track_count,
                }
                for entry in self.unmapped_genres
            ],
            "unresolved_records": list(self.unresolved_records),
        }
