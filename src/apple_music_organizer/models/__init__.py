"""Typed data models for songs, albums, extraction exports, and playlist proposals."""

from apple_music_organizer.models.groups import (
    OrganizationPlan,
    PlaylistProposal,
    UnmappedGenreEntry,
)
from apple_music_organizer.models.selection import (
    PlaylistSelection,
    SelectionCandidate,
    SelectionCategory,
)
from apple_music_organizer.models.song import (
    SCHEMA_VERSION,
    AlbumMetadata,
    ArtistCredit,
    CollectionExport,
    ExtractionStats,
    IdentityKind,
    Song,
)

__all__ = [
    "SCHEMA_VERSION",
    "AlbumMetadata",
    "ArtistCredit",
    "CollectionExport",
    "ExtractionStats",
    "IdentityKind",
    "OrganizationPlan",
    "PlaylistProposal",
    "PlaylistSelection",
    "SelectionCandidate",
    "SelectionCategory",
    "Song",
    "UnmappedGenreEntry",
]
