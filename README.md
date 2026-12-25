# Apple Music Favourite Songs Organizer (AMO)

> **Project status:** Phase 0 — Read-only feasibility spike. No playlist creation or mutation is implemented yet.

A safe, local-first Python CLI tool designed to read your Apple Music **Favourite Songs** collection through the official web player (using visible Playwright automation and manual sign-in) and organize generated playlists by:

1. Every credited **artist** (`AMO - Artist - <Artist>`)
2. Every **exact genre** (`AMO - Genre - <Exact Genre>`)
3. Every **broad genre category** mapped via a user-editable JSON config (`AMO - Broad Genre - <Category>`)

AMO is built around a strict safety contract: **no passwords, 2FA codes, cookie extraction, private/undocumented endpoints, or unconfirmed mutations.**

---

## Key Features (Planned & Current)

| Capability | Status |
|---|---|
| Installable `src/` Python package & CLI (`amo` / `python main.py`) | Implemented (Phase 0) |
| Visible Playwright persistent browser session with manual sign-in | Implemented (Phase 0) |
| Read-only DOM & accessibility probe for feasibility assessment | Implemented (Phase 0) |
| Synthetic local HTML fixture tests & GitHub Actions CI | Implemented (Phase 0) |
| Typed `Song` data model & atomic JSON persistence | Planned (Phase 1) |
| Artist normalization, genre mapping & grouping | Planned (Phase 2) |
| Dry-run preview & CSV reports | Planned (Phase 3) |
| Manifest-tracked playlist creation (opt-in `--apply`) | Gated on Phase 0 |
| Incremental idempotent sync & opt-in `--remove-stale` | Gated on Phase 0 |

## Safety & Privacy Design

- **Manual authentication only:** You sign in directly inside a visible Chromium window. The app never asks for or stores credentials, 2FA codes, cookies, or session tokens.
- **No private APIs:** Only visible, user-accessible DOM elements and standard UI actions are used.
- **Read-only by default:** Mutations (when implemented after feasibility verification) will require explicit `--apply` flags and interactive confirmation.
- **Strict playlist ownership:** Future sync logic will only touch playlists tracked in the local ownership manifest—never Favourite Songs or personal playlists.
- **Git-safe defaults:** `.gitignore` blocks `browser_profile/`, `data/*.json`, and `reports/` outputs so personal library data cannot be accidentally committed.

See [SECURITY.md](SECURITY.md) for the full security policy.

## Architecture

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the layered architecture, data flow diagram, and safety boundaries, and [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) for the phased roadmap and commit checkpoints.

```text
src/apple_music_organizer/
├── config.py                  # Typed AppConfig & safe local paths
├── cli.py                     # CLI entry point (amo / python -m / main.py)
├── browser/
│   └── session.py             # Visible persistent Playwright session manager
└── extraction/
    ├── selectors.py           # Centralized locator metadata (unverified until Phase 0 live run)
    └── dom_probe.py           # Read-only DOM & accessibility probe + Markdown report builder
```

## Windows 11 Setup

Prerequisites:
- Windows 11
- Python 3.11+ (tested with Python 3.13; if `py` defaults to a prerelease version, invoke `python` directly)
- Git

```powershell
# 1. Clone the repository
git clone <your-repo-url>
cd apple-music-organizer

# 2. Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install the package with browser and dev tools
python -m pip install --upgrade pip
pip install -e ".[browser,dev]"

# 4. Install Playwright's Chromium binary
playwright install chromium
```

> **Note:** On another Windows machine, the same four steps reproduce the exact environment using `pyproject.toml`.

## Usage (Phase 0)

You can invoke the CLI as `amo`, `python -m apple_music_organizer`, or `python main.py`:

```powershell
# Launch the official Apple Music web player in a visible browser window,
# sign in manually, navigate to Favourite Songs, and run a read-only DOM probe
amo connect

# Save the read-only feasibility report to reports/feasibility.md
amo connect --write-report

# Check implemented commands and current version
amo --help
amo version
```

Commands for later phases (`extract`, `group`, `preview`, `sync`) currently report that they are not implemented yet and remain gated on the Phase 0 feasibility decision.

## Running Tests & Quality Checks

All automated tests run against synthetic local fixtures and **never** connect to or modify a real Apple Music account.

```powershell
# Unit tests (fast, no browser required)
pytest tests/unit

# Safe integration tests using synthetic HTML fixtures in headless Chromium
pytest -m browser

# Lint and strict type checking
ruff check src tests
mypy
```

## Contributing

Contributions, bug reports, and documentation improvements are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) first. Never submit real Apple Music exports, screenshots containing personal library data, or browser profile files.

## License

Released under the [MIT License](LICENSE).
