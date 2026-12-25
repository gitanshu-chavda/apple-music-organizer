"""Manifest tracking Apple Music playlists positively owned by AMO.

Safety invariant:
- Never update a playlist based only on its name.
- Ownership requires ``owned=True`` AND a stable ``playlist_id`` (``p.<id>``)
  recorded by this application in ``data/sync_manifest.json``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from apple_music_organizer.models.song import SCHEMA_VERSION
from apple_music_organizer.processing.normalize import normalize_key
from apple_music_organizer.storage.json_store import read_json, write_json_atomic


@dataclass(frozen=True, slots=True)
class ManifestPlaylist:
    """Single AMO-created playlist entry tracked in ``data/sync_manifest.json``."""

    playlist_id: str
    name: str
    url: str
    created_by: str
    owned: bool
    verified_track_ids: tuple[str, ...]
    verified_row_count: int
    last_synced_utc: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "playlist_id": self.playlist_id,
            "name": self.name,
            "url": self.url,
            "created_by": self.created_by,
            "owned": self.owned,
            "verified_track_ids": list(self.verified_track_ids),
            "verified_row_count": self.verified_row_count,
            "last_synced_utc": self.last_synced_utc,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ManifestPlaylist:
        return cls(
            playlist_id=str(data["playlist_id"]),
            name=str(data["name"]),
            url=str(data.get("url", "")),
            created_by=str(data.get("created_by", "amo")),
            owned=bool(data.get("owned", False)),
            verified_track_ids=tuple(str(tid) for tid in data.get("verified_track_ids", ())),
            verified_row_count=int(data.get("verified_row_count", 0)),
            last_synced_utc=str(data.get("last_synced_utc", "")),
        )


@dataclass(frozen=True, slots=True)
class SyncManifest:
    """Schema-versioned manifest of all playlists created and owned by AMO."""

    schema_version: str
    updated_at_utc: str
    playlists: dict[str, ManifestPlaylist]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "updated_at_utc": self.updated_at_utc,
            "playlists": {pid: entry.to_dict() for pid, entry in sorted(self.playlists.items())},
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SyncManifest:
        raw_playlists = data.get("playlists", {})
        if not isinstance(raw_playlists, dict):
            raise ValueError("Expected 'playlists' object in sync manifest.")
        playlists = {
            str(pid): ManifestPlaylist.from_dict(entry)
            for pid, entry in raw_playlists.items()
            if isinstance(entry, dict)
        }
        return cls(
            schema_version=str(data.get("schema_version", SCHEMA_VERSION)),
            updated_at_utc=str(data.get("updated_at_utc", "")),
            playlists=playlists,
        )


def empty_manifest() -> SyncManifest:
    """Return an empty schema-versioned ``SyncManifest``."""
    return SyncManifest(
        schema_version=SCHEMA_VERSION,
        updated_at_utc=datetime.now(UTC).isoformat(timespec="seconds"),
        playlists={},
    )


def load_sync_manifest(path: Path) -> SyncManifest:
    """Load ``data/sync_manifest.json`` (returns an empty manifest if absent)."""
    if not path.exists():
        return empty_manifest()
    raw = read_json(path)
    if not isinstance(raw, dict):
        raise ValueError(f"Expected JSON object in sync manifest {path}")
    return SyncManifest.from_dict(raw)


def save_sync_manifest(path: Path, manifest: SyncManifest) -> Path:
    """Persist ``SyncManifest`` atomically to ``path``."""
    return write_json_atomic(path, manifest.to_dict())


def find_owned_playlist_by_name(
    manifest: SyncManifest,
    name: str,
) -> ManifestPlaylist | None:
    """Return an AMO-owned manifest entry matching ``name`` only if positively owned."""
    target_key = normalize_key(name)
    for entry in manifest.playlists.values():
        if entry.owned and entry.playlist_id and normalize_key(entry.name) == target_key:
            return entry
    return None


def verify_playlist_ownership(
    manifest: SyncManifest,
    *,
    playlist_id: str,
    expected_name: str,
) -> bool:
    """Confirm ``playlist_id`` is recorded as AMO-owned and matches ``expected_name``."""
    entry = manifest.playlists.get(playlist_id)
    if entry is None or not entry.owned:
        return False
    return normalize_key(entry.name) == normalize_key(expected_name)


def record_playlist_state(
    manifest: SyncManifest,
    entry: ManifestPlaylist,
) -> SyncManifest:
    """Return a new ``SyncManifest`` containing the updated ``entry``."""
    updated = dict(manifest.playlists)
    updated[entry.playlist_id] = entry
    return SyncManifest(
        schema_version=SCHEMA_VERSION,
        updated_at_utc=datetime.now(UTC).isoformat(timespec="seconds"),
        playlists=updated,
    )
