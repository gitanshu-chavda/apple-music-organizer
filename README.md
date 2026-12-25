# Apple Music Favourite Songs Organizer (AMO)

> **Project status:** Phases 0–4 implemented and verified live against Apple Music Web Player (`--browser chrome --storefront <code>`). Phase 5 (`--remove-stale`) is not implemented yet.

A safe, local-first Python CLI tool that reads your Apple Music **Favourite Songs** collection through the official web player (using visible Playwright automation and manual sign-in), optionally enriches multi-genre metadata from public album pages, and produces dry-run playlist plans organized by:

1. Every credited **artist** (`AMO - Artist - <Artist>`)
2. Every **exact genre** (`AMO - Genre - <Exact Genre>`)
3. Every **broad genre category** mapped via editable `config/genre_mapping.json` (`AMO - Broad Genre - <Category>`)

AMO is built around a strict safety contract: **no passwords, 2FA codes, cookie extraction, private/undocumented endpoints, or unconfirmed mutations.**

---

## Feature Status

| Capability | Status |
|---|---|
| Installable `src/` Python package & CLI (`amo` / `python -m apple_music_organizer` / `python main.py`) | Implemented |
| Visible Playwright persistent browser session with manual sign-in (`amo connect`) | Implemented (Phase 0) |
| Read-only DOM & accessibility feasibility probe | Implemented (Phase 0) |
| Favourite Songs source verification & incremental lazy-scroll extraction (`amo extract`) | Implemented (Phase 1) |
| Structured artist extraction, duplicate-anchor dedupe, `weak_identity` & `ambiguous_artists` flags | Implemented (Phase 1) |
| Optional album genre pass (`--fetch-genres`): JSON-LD preferred, subtitle fallback, album-ID cache | Implemented (Phase 1) |
| Atomic schema-versioned JSON/CSV persistence (`data/*.json`, `reports/*`) | Implemented (Phase 1) |
| Artist grouping, exact & broad genre grouping, generic `Music` filtering, `Unknown Genre` fallback (`amo group`) | Implemented (Phase 2) |
| Interactive searchable artist & genre selection (`amo select`) | Implemented (read-only) |
| Selected-only dry-run preview & offline synthetic demo (`amo preview --selection`, `amo demo`) | Implemented (Phase 3) |
| Synthetic HTML/JSON fixtures & GitHub Actions CI | Implemented |
| Manifest-gated playlist creation & track addition (`amo sync --apply`) | Implemented (Phase 4) |
| Stale track removal (`--remove-stale`) | Planned (Phase 5) |

## Known Limitations (Verified in Phase 0)

- **Browser & storefront requirement:** Bundled Playwright Chromium lacks Widevine DRM, and opening `/library/playlist/...` without a region code can land on a preview-only storefront (e.g., `/us/` vs. `/in/`). Pass `--browser chrome --storefront <code>` (or `--browser msedge`) so full playback and playlist menus load.
- **No displayed total song count:** Apple Music Web Player does not show a total track count on Favourite Songs, so extracted completeness cannot be independently cross-checked against a visible Apple total.
- **Album links omitted after batch 1:** Tracks past the first ~100 rows omit direct `/album/` links in the tracklist; `--fetch-genres` resolves them via a 2-hop `song -> album` lookup cached strictly by album catalog ID.
- **Unlinked tracks:** Some rows lack song/artist/album catalog links entirely. These are kept with conservative composite keys and flagged `weak_identity` + `ambiguous_artists` (skipped safely during `amo sync --apply` rather than guessed).
- **Stale track removal not yet implemented:** `amo sync --apply` only creates playlists and adds missing tracks. `--remove-stale` is planned for Phase 5.

## Safety & Privacy Design

- **Manual authentication only:** You sign in directly inside a visible Chromium window. AMO never asks for, reads, logs, or stores passwords, 2FA codes, cookies, or session tokens.
- **No private APIs:** Only visible rendered DOM elements and publicly embedded page markup (`MusicAlbum` JSON-LD / visible subtitle) are inspected.
- **No auto-created playlists:** AMO **never** automatically creates playlists for every discovered artist or genre. Use `amo select` to search, preview tracks, and explicitly confirm which playlists to include.
- **Strict read-only mode:** Favourite Songs and existing playlists are never modified.
- **Git-safe defaults:** `.gitignore` blocks `browser_profile/`, `data/*.json`, `reports/*`, and secret files so personal library data cannot be accidentally committed.

See [SECURITY.md](SECURITY.md) for full details.

## Architecture

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the layered architecture and dependency rules, and [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) for the phased roadmap and commit checkpoints.

```text
config/
└── genre_mapping.json                # Editable exact -> broad genre mapping

src/apple_music_organizer/
├── config.py                         # Immutable AppConfig & local path layout
├── cli.py                            # CLI (connect, extract, group, preview, demo, sync, version)
├── models/
│   ├── song.py                       # ArtistCredit, AlbumMetadata, Song, CollectionExport
│   ├── groups.py                     # PlaylistProposal, UnmappedGenreEntry, OrganizationPlan
│   └── selection.py                  # PlaylistSelection, SelectionCandidate, SelectionCategory
├── storage/
│   ├── json_store.py                 # Atomic JSON/CSV/text writers & album cache loader
│   └── manifest.py                   # SyncManifest ownership tracking (stable p.<id>)
├── browser/
│   └── session.py                    # Visible persistent Playwright session (Widevine Chrome/Edge support)
├── extraction/
│   ├── selectors.py                  # Verified Phase 0 selectors & probe roles
│   ├── dom_probe.py                  # Read-only DOM feasibility probe
│   ├── library_extractor.py          # Source verification & incremental lazy-scroll extractor
│   └── genre_enricher.py             # Optional album genre pass (JSON-LD + subtitle + cache)
├── processing/
│   ├── normalize.py                  # Unicode/whitespace normalization & generic genre filter
│   ├── artist_grouper.py             # Credited artist grouping (no naive splitting)
│   ├── genre_mapping.py              # Editable mapping loader & matcher
│   └── genre_grouper.py              # Exact & broad genre grouping + unmapped reporting
└── playlists/
    ├── selection.py                  # Simple artist picker (default) & --advanced selector
    ├── preview.py                    # Dry-run planner, CSV/JSON exports, Markdown summary
    ├── playlist_creator.py           # Phase 4 manifest-gated playlist creation & track adds
    └── sync_interface.py             # PlaylistManager protocol & DisabledPlaylistManager
```

## Windows 11 Setup

Prerequisites:
- Windows 11
- Python 3.11+ (tested with Python 3.13; invoke `python` directly if `py` defaults to a prerelease)
- Git

```powershell
# 1. Clone the repository
git clone <your-repo-url>
cd apple-music-organizer

# 2. Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install the package with browser and dev extras
python -m pip install --upgrade pip
pip install -e ".[browser,dev]"

# 4. Install Playwright's Chromium binary
playwright install chromium
```

## Usage

### Try the offline synthetic demo (no Apple Account required)

```powershell
amo demo
# Optional: write synthetic JSON/CSV/Markdown outputs to a folder
amo demo --output-dir reports/demo
```

### Read-only workflow against your Apple Music account

```powershell
# 1. Open Apple Music in a visible browser, sign in manually, and inspect DOM structure
amo connect --write-report

# 2. Extract Favourite Songs via incremental scrolling (saves data/favorites.json & data/normalized_favorites.json)
amo extract

# Optional: run album genre enrichment pass (JSON-LD preferred, subtitle fallback, cached by album ID)
amo extract --fetch-genres

# Optional: cap newly fetched albums during a partial run (cache is persisted between runs)
amo extract --fetch-genres --max-albums 25

# 3. Group extracted tracks into discovery JSON + unmapped CSV
amo group

# 4. Pick artist(s) from a simple numbered list:
#    - creates ONE separate playlist per selected artist (AMO - Artist - <Artist>)
#    - no genre playlists are included by default (genres remain opt-in via --advanced)
amo select

# (Or test offline with synthetic sample data; add --advanced for manual exact/broad genre picking)
amo select --input fixtures/synthetic/sample_favorites.json --output reports/demo_selection.json

# (Or pass artist name directly in one line)
amo select --artist "Aria Vance" --confirm

# (Tip: pass --browser chrome --storefront <code> so Widevine DRM and your subscribed region load)
amo --browser chrome --storefront in connect --write-report

# 5. Generate dry-run preview reports strictly for your confirmed selection
amo preview --selection data/playlist_selection.json

# 6. Inspect the Phase 4 sync plan (dry-run by default — no Apple Music changes)
amo sync

# 7. Apply ONLY selected AMO-owned playlists (requires --apply + interactive [y/N] confirmation)
amo --browser chrome --storefront in sync --apply
```

`--remove-stale` is part of Phase 5 and is not implemented yet.

## Running Tests & Quality Checks

All automated tests run strictly against local synthetic fixtures and **never** connect to or modify a real Apple Music account.

```powershell
ruff check src tests
ruff format --check src tests
mypy
pytest tests/unit
pytest -m browser
```

## Contributing & License

Please read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request. Released under the [MIT License](LICENSE).
