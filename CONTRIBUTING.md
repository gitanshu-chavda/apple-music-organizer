# Contributing to Apple Music Favourite Songs Organizer

Thank you for your interest in contributing! This project prioritizes **user safety, privacy, and honest capability reporting** over fragile workarounds.

## Ground Rules

1. **No credentials or private data:** Never commit Apple Account details, 2FA codes, cookies, session tokens, `browser_profile/`, real `data/*.json` exports, or real `reports/` files.
2. **No private/undocumented endpoints:** Do not add code that scrapes hidden APIs, extracts browser storage/cookies, or bypasses Apple Music access controls.
3. **Synthetic data only:** All tests, fixtures, and README examples must use fabricated track/artist/genre data.
4. **Stay faithful to the active phase:** Do not bypass the Phase 0 feasibility gate or introduce unconfirmed playlist mutations.

## Local Development Setup (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[browser,dev]"
playwright install chromium
```

## Quality Checks Before Opening a Pull Request

Run all checks locally:

```powershell
ruff check src tests
ruff format --check src tests
mypy
pytest tests/unit
pytest -m browser
```

## Coding Standards

- Python 3.11+ with strict type hints (`mypy --strict` compliant via `pyproject.toml`).
- Use `pathlib.Path` for filesystem paths.
- Keep selectors centralized in `src/apple_music_organizer/extraction/selectors.py` with documented rationale and verification status.
- Prefer small, single-purpose modules and pure functions where possible.
- Never claim a UI selector or browser action works unless it was verified against the live visible UI.

## Commit & Branch Workflow

- Use concise, imperative commit messages grouped by phase or logical change (e.g., `chore: scaffold Phase 0 package and CI`).
- Verify `git status` and `git diff --cached` before committing to ensure no private data or local profile artifacts are staged.
