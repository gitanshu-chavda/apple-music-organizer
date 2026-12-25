# Architecture Overview

Apple Music Favourite Songs Organizer (AMO) uses a clean, modular `src/` package layout designed for testability, strict safety boundaries, and reproducibility on Windows 11.

## Design Principles

1. **Strict Phase Gate:** Browser mutation features are not built until Phase 0 confirms what the official Apple Music web UI reliably exposes.
2. **Read-Only Core:** Data modeling, normalization, grouping, diffing, and reporting are pure Python modules with zero browser dependencies.
3. **Single Source for Selectors:** All UI locators and verification states live in `extraction/selectors.py`.
4. **Safe Automation:** Manual sign-in via persistent visible Chromium profile; no cookie/token extraction; no private endpoints.
5. **Portfolio-Grade Hygiene:** Strict `mypy`, `ruff`, synthetic fixture tests, CI automation, and Git exclusions for all personal data.

## System Layers

```mermaid
flowchart LR
    U["User (Manual Sign-In)"] --> B["browser/ (Playwright Session)"]
    B --> E["extraction/ (DOM Probe & Extractor)"]
    E --> S["storage/ (Atomic JSON & Manifest)"]
    S --> M["models/ (Typed Song & Playlist Models)"]
    M --> P["processing/ (Normalize & Group)"]
    P --> R["reports/ (Dry-Run Preview & CSVs)"]
    P --> L["playlists/ (Manifest-Gated Sync - Future)"]
    L --> B
```

> Modules shown for Phases 1–5 (`models/`, `processing/`, `storage/`, `playlists/`) are intentionally **not** created as empty stubs during Phase 0. Each package is added only when its phase begins.

## Current Package Layout (Phase 0)

| Path | Responsibility |
|---|---|
| `src/apple_music_organizer/config.py` | Immutable `AppConfig`, directory defaults (`pathlib.Path`), Apple Music URL constant |
| `src/apple_music_organizer/cli.py` | User-facing CLI (`connect`, `version`, clear phase-gated messages for future commands) |
| `src/apple_music_organizer/browser/session.py` | Launches official Apple Music URL in a visible persistent Chromium profile |
| `src/apple_music_organizer/extraction/selectors.py` | Centralized selector/role inventory marked with explicit verification status |
| `src/apple_music_organizer/extraction/dom_probe.py` | Read-only DOM/ARIA/table/link probe and Markdown feasibility report formatter |
| `main.py` | Thin compatibility wrapper forwarding to `apple_music_organizer.cli:main` |
| `fixtures/synthetic/sample_collection.html` | Fabricated local HTML collection used for deterministic integration tests |

## Testing Strategy

- **Unit tests (`tests/unit/`):** Fast, offline tests for config, CLI behavior, and (in later phases) pure normalization, grouping, genre mapping, and diffing functions.
- **Safe integration tests (`tests/integration/`):** Marked with `@pytest.mark.browser`; run Playwright Chromium strictly against local `file://` synthetic HTML fixtures. Automated tests **never** touch a real Apple Music account.
- **Live Phase 0 verification:** Performed interactively by the user with `amo connect --write-report` in a visible browser window. Output is written locally to `reports/feasibility.md` (gitignored).

## Privacy & Git Boundary

| Artifact | Committed to Git? |
|---|---|
| Source code, tests, docs, CI | Yes |
| `fixtures/synthetic/*` (fake data only) | Yes |
| `browser_profile/` | **Never** (gitignored) |
| `data/*.json` (real library exports) | **Never** (gitignored) |
| `reports/*` (CSV, logs, feasibility report) | **Never** (gitignored) |
| Secrets (`.env*`, `*.p8`, `*.pem`, `*.key`) | **Never** (gitignored) |
