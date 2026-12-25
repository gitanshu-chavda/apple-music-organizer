# Implementation Plan & Portfolio Roadmap

This plan aligns the **PRD** (`PRD.md`) and **working rules** (`AGENTS.md`) with the goal of building a clean, public, Windows-reproducible GitHub portfolio project—**without** sacrificing Phase 0 feasibility discipline or real functionality.

---

## Non-Negotiable Gates

- Do not publish or push to GitHub without explicit user approval.
- Do not skip Phase 0 or guess Apple Music DOM selectors.
- Do not implement playlist mutations until Phase 0 confirms `GO` or an approved `PARTIAL` workflow.
- Do not create empty placeholder modules for future phases.
- Keep all real library exports, browser profiles, and private reports out of Git.

---

## Phase 0 — Feasibility Spike & Portfolio Foundation *(Current)*

**Goal:** Establish a reproducible, tested, Git-initialized project foundation and verify what Apple Music's visible web UI genuinely exposes.

Deliverables:
1. Installable `src/` Python package (`pyproject.toml`, `requirements.txt`, `.python-version`, `main.py` shim).
2. Strict `.gitignore`, `LICENSE`, `CONTRIBUTING.md`, `SECURITY.md`, `README.md`, `docs/ARCHITECTURE.md`, `docs/IMPLEMENTATION_PLAN.md`.
3. GitHub Actions CI (`.github/workflows/ci.yml`) running `ruff`, `mypy`, unit tests, and synthetic browser fixture tests on Windows and Ubuntu.
4. Minimal visible Playwright browser session manager (`browser/session.py`).
5. Read-only DOM & accessibility probe (`extraction/dom_probe.py`) + centralized selector registry (`extraction/selectors.py`).
6. Synthetic local HTML fixture (`fixtures/synthetic/sample_collection.html`) + unit and fixture integration tests.
7. Python 3.13 `.venv` setup with Playwright and Chromium installed.
8. Live interactive run (`amo connect --write-report`) with manual user sign-in to generate `reports/feasibility.md` (gitignored).
9. Explicit Phase 0 exit decision: **GO**, **PARTIAL**, or **NO-GO**.

**Git checkpoint:**
- `chore: scaffold Phase 0 package, docs, CI, and read-only DOM probe`

---

## Phase 1 — Typed Data Model & Local Export *(Blocked on Phase 0)*

Deliverables:
- `models/song.py` (`Song` dataclass/Pydantic model using only verified fields).
- `storage/json_store.py` (schema versioning, atomic writes via temp file + replace).
- `extraction/library_extractor.py` (handles verified pagination/virtualization, deduplication, retry/backoff).
- CLI command: `amo extract` -> writes `data/favorites.json`, `data/normalized_favorites.json`.
- Unit tests + synthetic scrolling/virtualized HTML fixture tests.
- Commit checkpoint: `feat: implement typed Song model and read-only extractor`

---

## Phase 2 — Normalization, Genre Mapping & Grouping

Deliverables:
- `config/genre_mapping.json` (editable starter taxonomy).
- `processing/artist_grouper.py` (structured credited artists, no naive splitting, ambiguity flags).
- `processing/genre_mapping.py` (case/whitespace-normalized mapping preserving canonical names).
- `processing/genre_grouper.py` (exact & broad genre grouping, multi-genre membership, unmapped report).
- CLI command: `amo group` -> writes `data/artist_groups.json`, `data/exact_genre_groups.json`, `data/broad_genre_groups.json`, `reports/unmapped_genres.csv`.
- Comprehensive unit tests covering single/multi-artist, empty/ambiguous artists, single/multi-genre, unmapped/missing genres, duplicate IDs.
- Commit checkpoint: `feat: add artist normalization, genre mapping, and grouping`

---

## Phase 3 — Dry-Run Preview & Synthetic Demo

Deliverables:
- `playlists/preview.py` (`AMO - Artist - ...`, `AMO - Genre - ...`, `AMO - Broad Genre - ...`).
- CLI command: `amo preview` -> writes `reports/organization_preview.csv` and prints summary counts.
- Synthetic demo dataset (`fixtures/synthetic/sample_favorites.json`) + documented demo command (`amo demo` or `--input fixtures/...`) so portfolio visitors can test grouping & preview with zero Apple account!
- Unit & end-to-end offline integration tests.
- Commit checkpoint: `feat: add dry-run preview generator and synthetic demo mode`

---

## Phase 4 — Playlist Ownership & Safe Creation *(Only if Phase 0 confirms UI support)*

Deliverables:
- `storage/manifest.py` (records stable playlist IDs and sync metadata).
- `playlists/playlist_creator.py` (visible UI actions, post-action verification, conflict abort, bounded retries).
- Explicit `--apply` flag + interactive confirmation prompt.
- Ownership mismatch and mocked-page integration tests.
- Commit checkpoint: `feat: implement manifest-verified playlist creation`

---

## Phase 5 — Incremental Synchronization

Deliverables:
- `playlists/sync_manager.py` (diff current favourites vs. manifest, idempotent additions, metadata reconciliation, conservative fallback matching).
- Separate `--remove-stale` flag + confirmation for removals from AMO-owned playlists only.
- Tests for idempotent second sync, stale-track detection, fallback composite matching, and partial failure recovery.
- Commit checkpoint: `feat: add idempotent incremental sync with stale-track opt-in`

---

## Phase 6 — Portfolio Polish & Release Readiness

Deliverables:
- Sanitized architecture/demo walkthrough (using synthetic data only—no personal library screenshots).
- Complete Windows troubleshooting, re-authentication, and backup docs in `README.md`.
- Final verification: `ruff`, `mypy`, full `pytest` suite across Windows & Linux CI, fresh-clone install test.
- Optional tag `v0.1.0` after user approval.
- Commit checkpoint: `docs: finalize portfolio documentation for v0.1.0`
