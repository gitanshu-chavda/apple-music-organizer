# Antigravity Working Instructions
## Apple Music Favourite Songs Organizer

This file is the implementation contract for the coding agent. Read `PRD.md` first, then follow this file. The PRD defines product requirements; this file defines how to work safely and efficiently.

---

## A. Mission

Build a Windows 11 Python application that uses Apple Music's automatically maintained Favourite Songs collection as its only input and generates/maintains:

1. One playlist per credited artist.
2. One playlist per exact genre.
3. One playlist per broad genre category.

Multiple credited artists means the song goes into every credited artist's playlist. Multiple genres means it goes into every matching exact and broad genre playlist.

The user has a normal Apple Account and no Apple Developer access. The default route is visible browser automation with Playwright, subject to a feasibility check.

## B. Non-negotiable safety rules

1. Never ask for or store the Apple Account password, 2FA code, cookies, session tokens or browser local storage.
2. Authentication is manual in a visible browser.
3. Do not extract browser cookies or tokens.
4. Do not use undocumented/private Apple endpoints, reverse-engineered APIs, hidden network calls or access-control bypasses.
5. Do not modify Favourite Songs.
6. Do not modify unrelated playlists.
7. Do not delete songs from the library.
8. Only modify playlists positively identified as created and owned by this app.
9. Default to read-only extraction and dry-run.
10. Mutations require `--apply` and interactive confirmation.
11. Removing stale songs requires a separate `--remove-stale` option and confirmation.
12. Never invent metadata or pretend an unsupported browser operation succeeded.
13. If a capability is unavailable through visible UI, stop and explain the limitation; ask before choosing another integration route.
14. Do not commit `browser_profile/`, secrets, user exports or private reports.

## C. First action: inspect, don't code blindly

Before changing files:

- Inspect repository tree and existing code.
- Inspect Python version and environment.
- Check whether there is an existing README, configuration, tests or git history.
- Do not overwrite existing user work.
- Identify any existing browser automation or Apple Music code.
- Summarize findings and propose a phased plan.
- Then implement Phase 0 only.

If the repository is empty, create the structure below. If it already has a structure, adapt rather than duplicating modules.

## D. Required project structure

```text
apple-music-organizer/
├── main.py
├── config.py
├── README.md
├── PRD.md
├── AGENTS.md
├── requirements.txt
├── .gitignore
├── browser/
│   ├── __init__.py
│   └── apple_music.py
├── extraction/
│   ├── __init__.py
│   └── library_extractor.py
├── models/
│   ├── __init__.py
│   └── song.py
├── processing/
│   ├── __init__.py
│   ├── artist_grouper.py
│   ├── genre_grouper.py
│   └── genre_mapping.py
├── storage/
│   ├── __init__.py
│   ├── json_store.py
│   └── manifest.py
├── playlists/
│   ├── __init__.py
│   ├── preview.py
│   ├── playlist_creator.py
│   └── sync_manager.py
├── reports/
├── data/
├── browser_profile/
└── tests/
```

Do not create empty modules just to match this tree. Implement only what the current phase needs.

## E. Phased implementation plan

### Phase 0 — Feasibility spike (read-only)

Goal: establish what can genuinely be done through the official Apple Music web player without developer credentials.

Tasks:
1. Set up a Python virtual environment.
2. Install Playwright and Chromium.
3. Open `https://music.apple.com/` in a visible persistent browser profile.
4. Ask the user to sign in manually.
5. Ask the user to navigate to Favourite Songs if it is not already open.
6. Verify the page/collection identity through visible UI.
7. Inspect accessible DOM roles, labels, links and rendered content.
8. Determine whether the list is virtualized or lazy-loaded.
9. Determine whether track title, stable track identity, structured artist list and genre metadata are available through visible UI.
10. Test a read-only extraction of a small sample.
11. Save a feasibility report under `reports/feasibility.md`.

Important:
- Do not assume `[role="row"]` is correct.
- Do not invent selectors based on guesses.
- Inspect the actual DOM and accessible names.
- Prefer role/label-based locators and stable visible UI structure.
- Do not scrape hidden network endpoints or application internals.
- Do not perform playlist mutations in this phase.

Phase 0 exit decision:
- **GO:** The visible UI reliably exposes the required information and can be navigated without hidden APIs. Proceed to Phase 1.
- **PARTIAL:** Some metadata is unavailable. Report precisely what is missing and propose a user-approved fallback, such as a manual CSV export/import or a supported source.
- **NO-GO:** The required data/actions cannot be accessed through supported UI. Stop; do not create a fragile or unsafe workaround.

### Phase 1 — Data model and local export

Create a typed `Song` model. Suggested fields:

- `track_id: str | None`
- `title: str`
- `artists: list[str]`
- `genres: list[str]`
- `album: str | None`
- `duration_ms: int | None`
- `source: str`
- `source_url: str | None`
- `metadata_warnings: list[str]`

Use only fields that are actually available. Unknown values remain null/empty.

Persist:
- `data/favorites.json`
- `data/normalized_favorites.json`

Use schema versioning and atomic writes. Do not save authentication data.

### Phase 2 — Normalize and group

Implement pure functions with unit tests:

- `normalize_text(value)`
- `normalize_artists(song)`
- `group_by_artist(songs)`
- `group_by_exact_genre(songs)`
- `group_by_broad_genre(songs)`

Artist handling:
- Use a structured list of credited artists if available.
- Preserve original artist spelling for display.
- Do not split combined artist strings naively on commas, ampersands or `feat.`.
- If artist parsing is ambiguous, mark it and report it.

Genre handling:
- Exact genre is the source metadata string.
- Broad genres come only from editable `config/genre_mapping.json`.
- Unmapped genres go into an unmapped report.
- Songs without genre metadata are report-only by default.
- Multiple genres produce membership in multiple playlists.

Create:
- `data/artist_groups.json`
- `data/exact_genre_groups.json`
- `data/broad_genre_groups.json`
- `reports/unmapped_genres.csv`

### Phase 3 — Dry-run preview

Generate a proposed action plan without changing Apple Music.

Playlist naming:
- `AMO - Artist - <Artist>`
- `AMO - Genre - <Exact Genre>`
- `AMO - Broad Genre - <Broad Category>`

Show:
- songs extracted;
- artist count;
- exact genre count;
- broad genre count;
- proposed playlists;
- additions;
- removals;
- missing/ambiguous metadata;
- ownership uncertainties.

Create `reports/organization_preview.csv`.

### Phase 4 — Playlist ownership and creation

Only implement if Phase 0 confirms the visible UI supports it reliably.

- Record every created playlist's stable ID in `data/sync_manifest.json`.
- Never update a playlist based only on its name.
- If stable IDs are unavailable, stop and request manual ownership confirmation.
- Do not overwrite an existing playlist with a conflicting name.
- Add songs through visible, supported UI actions.
- Verify each action after it occurs.
- Handle partial failures and retry without duplicate additions.

### Phase 5 — Incremental synchronization

- Compare current Favourite Songs membership with last successful manifest.
- Add newly favourited tracks.
- Optionally remove unfavourited tracks from AMO-owned playlists only.
- Reconcile metadata changes.
- Use stable track IDs when available.
- Use conservative fallback matching only when necessary.
- Ensure idempotency.
- Require `--apply` for all changes.
- Require `--remove-stale` plus confirmation for removals.

### Phase 6 — Documentation and release

Update README with:
- prerequisites;
- Windows setup;
- first-time manual login;
- commands;
- dry-run workflow;
- apply workflow;
- recovery/re-authentication;
- limitations;
- troubleshooting;
- backup and safety notes.

## F. Genre mapping

Create editable `config/genre_mapping.json`. Use this as a starter, not as a complete authoritative taxonomy:

```json
{
  "Dance Pop": ["Pop"],
  "Electropop": ["Electronic"],
  "Alternative Rock": ["Rock"],
  "Hard Rock": ["Rock"],
  "Indie Rock": ["Rock"],
  "Trap": ["Hip-Hop"],
  "Rap": ["Hip-Hop"],
  "Contemporary R&B": ["R&B"],
  "Bollywood": ["Indian Music"],
  "Indian Pop": ["Indian Music"],
  "Indian Classical": ["Classical"],
  "Film Scores": ["Soundtracks"]
}
```

Mapping must support case-insensitive/whitespace-normalized matching while retaining canonical labels. Do not infer missing genres. Report unmapped genres for user review.

## G. Command-line interface

Implement commands incrementally. Target interface:

```powershell
# Open browser and manually sign in / verify source
python main.py connect

# Read-only extraction
python main.py extract

# Group local extracted data
python main.py group

# Preview proposed playlists and changes
python main.py preview

# Apply additions/playlist creation (interactive confirmation)
python main.py sync --apply

# Also remove tracks no longer in Favourite Songs (separate opt-in)
python main.py sync --apply --remove-stale
```

If a command is not implemented yet, show a helpful message instead of silently doing nothing.

## H. Testing requirements

Unit tests must cover:
- one artist;
- multiple artists;
- empty artist list;
- ambiguous combined artist string;
- one exact genre;
- multiple exact genres;
- mapped broad genre;
- unmapped genre;
- missing genre;
- duplicate track IDs;
- stable ID matching;
- fallback composite matching;
- idempotent second sync;
- stale-track detection;
- ownership mismatch.

Browser tests:
- Prefer saved HTML fixtures or mocked pages.
- Never mutate a real Apple Music account during tests.
- Use an explicit test flag and test fixtures.
- Keep tests deterministic.

## I. Engineering standards

- Python 3.11+ unless dependency compatibility requires otherwise.
- Type hints for public functions.
- Small, single-purpose modules.
- Clear exceptions and actionable error messages.
- Structured logging; never log secrets.
- Avoid broad `except Exception` unless re-raising or logging with context.
- Use `pathlib.Path`.
- Use atomic JSON writes.
- Keep selectors in one place and document why each selector is used.
- Use bounded retries and reasonable delays.
- Avoid excessive parallel browser actions.
- Do not claim success until the UI confirms the action.
- Run formatting/linting only if configured; do not introduce heavy tooling without need.

## J. Git and privacy

Add `.gitignore` entries for:

```gitignore
venv/
.venv/
__pycache__/
.pytest_cache/
browser_profile/
data/*.json
reports/*.csv
reports/*.log
*.p8
.env
.env.*
```

If the user wants sample fixtures committed, create synthetic fixtures with fake tracks. Never commit real library exports or browser profile data.

## K. How the agent should work with the user

- Explain the plan before large changes.
- Work one phase at a time.
- After each phase, summarize files changed, tests run, results and blockers.
- Ask for user input only when a real decision or manual browser action is needed.
- Do not repeatedly ask questions already answered in the PRD.
- Do not start playlist mutation until extraction, grouping, preview and ownership tests pass.
- Do not ask the user to paste passwords, 2FA codes, cookies or tokens.
- If Apple changes the UI, inspect it again rather than guessing selectors.
- If a feature is not feasible through supported visible UI, explain the limitation and stop that feature.

## L. First task to execute

Start now with **Phase 0 only**:

1. Inspect the repository and environment.
2. Create or update `.gitignore`.
3. Create a minimal Playwright connection module.
4. Launch the official Apple Music website in a visible persistent browser profile.
5. Let the user manually sign in and navigate to Favourite Songs.
6. Inspect the visible page and accessible DOM.
7. Test read-only extraction of a small sample.
8. Write `reports/feasibility.md`.
9. Report whether the project can safely proceed, what metadata is actually available, and what remains unknown.

Do not implement playlist creation or synchronization yet.
