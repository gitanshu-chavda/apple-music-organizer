# Architecture Overview

Apple Music Favourite Songs Organizer (AMO) uses a clean, modular `src/` package layout designed for testability, strict safety boundaries, and reproducibility on Windows 11.

## Design Principles

1. **Strict Phase Gate:** Browser mutation features remain disabled (`DisabledPlaylistManager`) until the official Apple Music web UI reliably exposes playlist creation/editing controls.
2. **One-Way Dependency Rule:** Pure core modules (`models/`, `processing/`, `storage/`, `playlists/`) have **zero browser dependencies**. `extraction/` depends on `processing/normalize.py`, never the reverse.
3. **Single Source for Selectors:** Verified Phase 0 selectors and generic probe roles live exclusively in `extraction/selectors.py`.
4. **Safe Automation:** Manual sign-in via persistent visible Chromium profile; no cookie/token extraction; no private endpoints.
5. **Portfolio-Grade Hygiene:** Strict `mypy`, `ruff`, synthetic fixture tests, CI automation, and Git exclusions for all personal data.

## System Layers

```mermaid
flowchart LR
    U["User (Manual Sign-In)"] --> B["browser/ (Playwright Session)"]
    B --> E["extraction/ (Extractor & Genre Enricher)"]
    E --> M["models/ (Typed Song & Group Models)"]
    E --> S["storage/ (Atomic JSON/CSV & Album Cache)"]
    S --> P["processing/ (Normalize, Map & Group)"]
    M --> P
    P --> SEL["playlists/selection.py (Interactive Search & Filter)"]
    SEL --> R["playlists/preview.py (Selected-Only Dry-Run)"]
    R --> D["playlists/sync_interface.py (Disabled Stub)"]
```

## Package Layout (Phases 0–3)

| Path | Responsibility |
|---|---|
| `config/genre_mapping.json` | User-editable exact-to-broad genre mapping taxonomy |
| `src/apple_music_organizer/config.py` | Immutable `AppConfig` and safe local directory/file paths |
| `src/apple_music_organizer/cli.py` | CLI entry point (`connect`, `extract`, `group`, `preview`, `demo`, `sync`, `version`) |
| `src/apple_music_organizer/models/song.py` | `ArtistCredit`, `AlbumMetadata`, `Song`, `ExtractionStats`, `CollectionExport` |
| `src/apple_music_organizer/models/groups.py` | `PlaylistProposal`, `UnmappedGenreEntry`, `OrganizationPlan` |
| `src/apple_music_organizer/storage/json_store.py` | Atomic sibling-temp writes for JSON/CSV/text and album-ID cache persistence |
| `src/apple_music_organizer/browser/session.py` | Visible persistent Chromium session manager |
| `src/apple_music_organizer/extraction/selectors.py` | Verified Phase 0 Apple Music selectors & generic probe roles |
| `src/apple_music_organizer/extraction/dom_probe.py` | Phase 0 read-only DOM/ARIA feasibility probe |
| `src/apple_music_organizer/extraction/library_extractor.py` | Favourite Songs verification, incremental scrolling, dedupe, weak-identity flags |
| `src/apple_music_organizer/extraction/genre_enricher.py` | Optional `--fetch-genres` pass (`MusicAlbum` JSON-LD -> subtitle fallback, 2-hop, album-ID cache) |
| `src/apple_music_organizer/processing/normalize.py` | Unicode/whitespace normalization & generic genre filter (`Music` excluded) |
| `src/apple_music_organizer/processing/artist_grouper.py` | Credited artist grouping (never splits combined strings heuristically) |
| `src/apple_music_organizer/processing/genre_mapping.py` | Case/whitespace-normalized exact-to-broad mapping loader |
| `src/apple_music_organizer/processing/genre_grouper.py` | Exact/broad genre grouping, `Unknown Genre` fallback, unmapped report |
| `src/apple_music_organizer/models/selection.py` | `PlaylistSelection`, `SelectionCandidate`, `SelectionCategory` |
| `src/apple_music_organizer/playlists/selection.py` | Interactive searchable artist/genre selector & strict selection filter |
| `src/apple_music_organizer/playlists/preview.py` | `AMO -` playlist naming, dry-run summary Markdown, CSV/JSON exports |
| `src/apple_music_organizer/playlists/sync_interface.py` | `PlaylistManager` protocol & `DisabledPlaylistManager` (Phase 0 limitation guard) |

## Key Phase 0 Decisions Embedded in Design

- **Scroll completion:** Uses incremental `0.8 × clientHeight` steps on `div#scrollable-page[data-testid="main-section"]` with `3–5` consecutive stable bottom checks (never a single jump to `scrollHeight`).
- **Missing album links:** Rows past the initial ~100 omit `/album/` links in the tracklist; `genre_enricher.py` resolves them via a 2-hop `song -> album` lookup and caches strictly by catalog `album_id`.
- **Unlinked rows:** Rows with no catalog links receive conservative composite keys, `weak_identity`, and `ambiguous_artists` warnings without silent merging or heuristic splitting.
- **Genre source:** `MusicAlbum` JSON-LD is preferred for multi-genre accuracy; visible `<Genre> · <Year>` header subtitle is the fallback; generic `"Music"` is kept in `raw_genres` and excluded from playlist grouping; missing genres become `Unknown Genre`.
- **User-selected playlists only:** `amo select` persists explicit user choices to `data/playlist_selection.json`. Unselected artists and genres are guaranteed to be excluded from selected previews and any future write operation.
- **Mutation gate:** `PlaylistManager` defines the future boundary, while `DisabledPlaylistManager` explicitly refuses all writes until `New Playlist` / `Add to Playlist` controls are verified in a live session.

## Testing Strategy

- **Unit tests (`tests/unit/`):** Pure offline tests covering config, CLI, extraction helpers, artist dedupe, weak identity/ambiguity flags, JSON-LD/subtitle genre parsing, generic filtering, album caching, grouping, dry-run preview, atomic storage, and disabled sync stub.
- **Safe integration tests (`tests/integration/`):** Marked with `@pytest.mark.browser`; run headless Chromium strictly against local `file://` synthetic HTML fixtures (lazy-scrolling collection, duplicate artist anchors, 2-hop song→album link, JSON-LD album, subtitle-only album). Never touches a real Apple Music account.
