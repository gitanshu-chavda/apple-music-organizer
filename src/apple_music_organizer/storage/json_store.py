"""Atomic JSON, CSV, and text writers plus typed loaders for local artifacts.

Safety invariants:
- Writes go through a sibling temporary file and atomic ``Path.replace``.
- Never persists authentication cookies, tokens, or browser storage.
"""

from __future__ import annotations

import csv
import io
import json
import os
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from apple_music_organizer.models.selection import PlaylistSelection
from apple_music_organizer.models.song import SCHEMA_VERSION, AlbumMetadata, CollectionExport


def write_text_atomic(path: Path, content: str) -> Path:
    """Atomically write UTF-8 text to ``path`` using a temporary sibling file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=path.parent,
        prefix=f".{path.stem}_",
        suffix=".tmp",
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        tmp_path.replace(path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise
    return path


def write_json_atomic(path: Path, payload: Any) -> Path:
    """Atomically write pretty-formatted UTF-8 JSON to ``path``."""
    encoded = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    return write_text_atomic(path, encoded)


def write_csv_atomic(
    path: Path,
    headers: Sequence[str],
    rows: Iterable[Sequence[object]],
) -> Path:
    """Atomically write UTF-8 CSV rows with header line to ``path``."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(headers)
    for row in rows:
        writer.writerow(row)
    return write_text_atomic(path, buffer.getvalue())


def read_json(path: Path) -> Any:
    """Load and parse a UTF-8 JSON file from ``path``."""
    return json.loads(path.read_text(encoding="utf-8"))


def save_collection_export(path: Path, export: CollectionExport) -> Path:
    """Persist a ``CollectionExport`` atomically as schema-versioned JSON."""
    return write_json_atomic(path, export.to_dict())


def load_collection_export(path: Path) -> CollectionExport:
    """Load a ``CollectionExport`` from JSON."""
    raw = read_json(path)
    if not isinstance(raw, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return CollectionExport.from_dict(raw)


def save_album_cache(path: Path, cache: Mapping[str, AlbumMetadata]) -> Path:
    """Persist album catalog ID -> ``AlbumMetadata`` cache atomically."""
    payload = {
        "schema_version": SCHEMA_VERSION,
        "albums": {album_id: meta.to_dict() for album_id, meta in sorted(cache.items())},
    }
    return write_json_atomic(path, payload)


def load_album_cache(path: Path) -> dict[str, AlbumMetadata]:
    """Load an album genre cache from ``path`` (returns empty dict if missing)."""
    if not path.exists():
        return {}
    raw = read_json(path)
    if not isinstance(raw, dict):
        raise ValueError(f"Expected JSON object in album cache {path}")
    albums = raw.get("albums", {})
    if not isinstance(albums, dict):
        raise ValueError(f"Expected 'albums' object in album cache {path}")
    return {
        str(album_id): AlbumMetadata.from_dict(meta)
        for album_id, meta in albums.items()
        if isinstance(meta, dict)
    }


def save_playlist_selection(path: Path, selection: PlaylistSelection) -> Path:
    """Persist explicit user playlist choices atomically."""
    return write_json_atomic(path, selection.to_dict())


def load_playlist_selection(path: Path) -> PlaylistSelection:
    """Load explicit user playlist choices from JSON."""
    raw = read_json(path)
    if not isinstance(raw, dict):
        raise ValueError(f"Expected JSON object in selection file {path}")
    return PlaylistSelection.from_dict(raw)
