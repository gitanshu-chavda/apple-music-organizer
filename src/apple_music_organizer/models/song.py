"""Typed models for extracted Apple Music tracks, artists, and album metadata."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Literal

SCHEMA_VERSION = "1.0"
IdentityKind = Literal["catalog_id", "weak_identity"]


@dataclass(frozen=True, slots=True)
class ArtistCredit:
    """Single credited artist extracted from visible UI links or fallback text."""

    name: str
    artist_id: str | None = None
    url: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "artist_id": self.artist_id,
            "url": self.url,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ArtistCredit:
        return cls(
            name=str(data["name"]),
            artist_id=_opt_str(data.get("artist_id")),
            url=_opt_str(data.get("url")),
        )


@dataclass(frozen=True, slots=True)
class AlbumMetadata:
    """Cached genre metadata fetched from an Apple Music album page."""

    album_id: str
    album_url: str
    raw_genres: tuple[str, ...]
    source: Literal["json_ld", "subtitle", "none"]
    fetched_at_utc: str
    subtitle_text: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "album_id": self.album_id,
            "album_url": self.album_url,
            "raw_genres": list(self.raw_genres),
            "source": self.source,
            "fetched_at_utc": self.fetched_at_utc,
            "subtitle_text": self.subtitle_text,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AlbumMetadata:
        raw_source = str(data.get("source", "none"))
        source: Literal["json_ld", "subtitle", "none"] = (
            raw_source  # type: ignore[assignment]
            if raw_source in {"json_ld", "subtitle", "none"}
            else "none"
        )
        return cls(
            album_id=str(data["album_id"]),
            album_url=str(data["album_url"]),
            raw_genres=tuple(str(g) for g in data.get("raw_genres", ())),
            source=source,
            fetched_at_utc=str(data.get("fetched_at_utc", "")),
            subtitle_text=_opt_str(data.get("subtitle_text")),
        )


@dataclass(frozen=True, slots=True)
class Song:
    """Typed track record containing only metadata genuinely exposed by visible UI."""

    track_id: str | None
    composite_key: str
    identity_kind: IdentityKind
    title: str
    artists: tuple[ArtistCredit, ...]
    artist_display: str
    album: str | None
    album_id: str | None
    album_url: str | None
    song_url: str | None
    duration_ms: int | None
    duration_text: str | None
    raw_genres: tuple[str, ...]
    genres: tuple[str, ...]
    genre_source: str | None
    source: str
    source_url: str | None
    metadata_warnings: tuple[str, ...]

    @property
    def canonical_key(self) -> str:
        """Stable key for deduplication and grouping without merging ambiguous rows."""
        if self.track_id:
            return f"catalog:{self.track_id}"
        return f"weak:{self.composite_key}"

    def with_genres(
        self,
        *,
        raw_genres: tuple[str, ...],
        genres: tuple[str, ...],
        genre_source: str,
        album_id: str | None = None,
        album_url: str | None = None,
        add_warnings: tuple[str, ...] = (),
        remove_warnings: frozenset[str] = frozenset(),
    ) -> Song:
        """Return a new ``Song`` enriched with genre/album data and updated warnings."""
        warnings: list[str] = [w for w in self.metadata_warnings if w not in remove_warnings]
        for warning in add_warnings:
            if warning not in warnings:
                warnings.append(warning)
        return replace(
            self,
            raw_genres=raw_genres,
            genres=genres,
            genre_source=genre_source,
            album_id=album_id if album_id is not None else self.album_id,
            album_url=album_url if album_url is not None else self.album_url,
            metadata_warnings=tuple(warnings),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "track_id": self.track_id,
            "composite_key": self.composite_key,
            "identity_kind": self.identity_kind,
            "title": self.title,
            "artists": [a.to_dict() for a in self.artists],
            "artist_display": self.artist_display,
            "album": self.album,
            "album_id": self.album_id,
            "album_url": self.album_url,
            "song_url": self.song_url,
            "duration_ms": self.duration_ms,
            "duration_text": self.duration_text,
            "raw_genres": list(self.raw_genres),
            "genres": list(self.genres),
            "genre_source": self.genre_source,
            "source": self.source,
            "source_url": self.source_url,
            "metadata_warnings": list(self.metadata_warnings),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Song:
        raw_kind = str(data.get("identity_kind", "weak_identity"))
        identity_kind: IdentityKind = "catalog_id" if raw_kind == "catalog_id" else "weak_identity"
        raw_dur = data.get("duration_ms")
        duration_ms = int(raw_dur) if raw_dur is not None else None
        return cls(
            track_id=_opt_str(data.get("track_id")),
            composite_key=str(data["composite_key"]),
            identity_kind=identity_kind,
            title=str(data["title"]),
            artists=tuple(ArtistCredit.from_dict(a) for a in data.get("artists", ())),
            artist_display=str(data.get("artist_display", "")),
            album=_opt_str(data.get("album")),
            album_id=_opt_str(data.get("album_id")),
            album_url=_opt_str(data.get("album_url")),
            song_url=_opt_str(data.get("song_url")),
            duration_ms=duration_ms,
            duration_text=_opt_str(data.get("duration_text")),
            raw_genres=tuple(str(g) for g in data.get("raw_genres", ())),
            genres=tuple(str(g) for g in data.get("genres", ())),
            genre_source=_opt_str(data.get("genre_source")),
            source=str(data.get("source", "Favourite Songs")),
            source_url=_opt_str(data.get("source_url")),
            metadata_warnings=tuple(str(w) for w in data.get("metadata_warnings", ())),
        )


@dataclass(frozen=True, slots=True)
class ExtractionStats:
    """Audit metrics and limitations recorded during collection extraction."""

    unique_track_count: int
    duplicate_sightings: int
    total_raw_sightings: int
    catalog_id_count: int
    weak_identity_count: int
    ambiguous_artist_count: int
    missing_album_link_count: int
    missing_genre_count: int
    scroll_steps: int
    stopped_reason: str
    displayed_total_count: int | None
    limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "unique_track_count": self.unique_track_count,
            "duplicate_sightings": self.duplicate_sightings,
            "total_raw_sightings": self.total_raw_sightings,
            "catalog_id_count": self.catalog_id_count,
            "weak_identity_count": self.weak_identity_count,
            "ambiguous_artist_count": self.ambiguous_artist_count,
            "missing_album_link_count": self.missing_album_link_count,
            "missing_genre_count": self.missing_genre_count,
            "scroll_steps": self.scroll_steps,
            "stopped_reason": self.stopped_reason,
            "displayed_total_count": self.displayed_total_count,
            "limitations": list(self.limitations),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ExtractionStats:
        displayed = data.get("displayed_total_count")
        return cls(
            unique_track_count=int(data.get("unique_track_count", 0)),
            duplicate_sightings=int(data.get("duplicate_sightings", 0)),
            total_raw_sightings=int(data.get("total_raw_sightings", 0)),
            catalog_id_count=int(data.get("catalog_id_count", 0)),
            weak_identity_count=int(data.get("weak_identity_count", 0)),
            ambiguous_artist_count=int(data.get("ambiguous_artist_count", 0)),
            missing_album_link_count=int(data.get("missing_album_link_count", 0)),
            missing_genre_count=int(data.get("missing_genre_count", 0)),
            scroll_steps=int(data.get("scroll_steps", 0)),
            stopped_reason=str(data.get("stopped_reason", "")),
            displayed_total_count=int(displayed) if displayed is not None else None,
            limitations=tuple(str(item) for item in data.get("limitations", ())),
        )


@dataclass(frozen=True, slots=True)
class CollectionExport:
    """Versioned JSON container for raw or enriched Favourite Songs exports."""

    schema_version: str
    captured_at_utc: str
    source_collection: str
    source_url: str | None
    stats: ExtractionStats
    songs: tuple[Song, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "captured_at_utc": self.captured_at_utc,
            "source_collection": self.source_collection,
            "source_url": self.source_url,
            "stats": self.stats.to_dict(),
            "songs": [s.to_dict() for s in self.songs],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CollectionExport:
        return cls(
            schema_version=str(data.get("schema_version", SCHEMA_VERSION)),
            captured_at_utc=str(data.get("captured_at_utc", "")),
            source_collection=str(data.get("source_collection", "Favourite Songs")),
            source_url=_opt_str(data.get("source_url")),
            stats=ExtractionStats.from_dict(dict(data.get("stats", {}))),
            songs=tuple(Song.from_dict(item) for item in data.get("songs", ())),
        )


def _opt_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
