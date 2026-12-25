# Product Requirements Document (PRD)
## Apple Music Favourite Songs Organizer

**Document status:** Ready for implementation  
**Product name:** Apple Music Favourite Songs Organizer (AMO)  
**Target platform:** Windows 11  
**Implementation language:** Python  
**Primary interface:** Local browser automation using Playwright  
**Source collection:** Apple Music's automatically maintained **Favourite Songs** collection  
**Last updated:** 25 December 2026

---

## 1. Product summary

Build a local Python application that reads the user's Apple Music **Favourite Songs** collection and creates/maintains generated playlists organized by:

1. Every credited artist on a song.
2. Exact genre metadata.
3. Broad genre categories derived from a configurable mapping.

The application must preserve the user's original library and all pre-existing playlists. It must only manage playlists that it created and can positively identify as its own.

The application is intended for the user's Windows 11 computer. The user has a normal Apple Account and does **not** currently have Apple Developer access or an Apple Music API developer token.

## 2. Problem statement

Apple Music can filter songs and supports Smart Playlists in some desktop workflows, but it does not provide a convenient built-in operation to automatically generate and maintain one playlist per artist and per genre from the user's Favourite Songs collection.

The user wants to keep using Apple's Favourite Songs mechanism as the source of truth, while automatically maintaining a browsable set of artist and genre playlists.

## 3. Goals

- Read only songs that are currently in Apple Music Favourite Songs.
- Organize discovered artists and genres in an interactive, searchable selector so the user explicitly chooses which playlists to create.
- Never automatically create playlists for every discovered artist or genre.
- Include collaborations in every credited artist's playlist when that artist is selected (without creating unselected artists' playlists).
- Synchronize only user-selected, AMO-owned generated playlists on repeated runs.
- Detect newly favourited and unfavourited songs.
- Prevent duplicate playlist creation and duplicate track entries.
- Provide a dry-run preview and report before making changes.
- Keep credentials and browser session data local.
- Be resilient to pagination, virtualized lists, loading delays and partial failures.
- Make uncertain metadata or unsupported UI states visible rather than silently guessing.

## 4. Non-goals

- Organizing the entire Apple Music library independently of Favourite Songs.
- Deleting songs from the user's library.
- Editing, deleting or replacing the source Favourite Songs collection.
- Modifying user-created playlists that are not explicitly owned by this application.
- Downloading, copying or redistributing audio files.
- Circumventing Apple authentication, DRM, access controls or rate limits.
- Using undocumented private APIs, reverse-engineered endpoints, hidden tokens or credential scraping.
- Requiring a paid Apple Developer membership as the default implementation.
- Guessing genres from artist names or song titles when metadata is absent.
- Running unattended cloud automation against the user's Apple Account.

## 5. User decisions and fixed product rules

These decisions are requirements, not open questions:

| Area | Decision |
|---|---|
| Source | Apple Music automatically maintained Favourite Songs collection |
| Artist organization | Interactive, searchable user selection; ONE separate playlist per explicitly selected artist |
| Multiple artists | Include the track in every selected credited artist's playlist; never create playlists for unselected artists |
| Genre organization | Optional via `--advanced` / explicit `--exact-genre` or `--broad-genre` flags (default `amo select` is selected-artists-only) |
| Confirmation rule | Final preview of selected playlist names, song counts, and explicit confirmation before any future write |
| Multiple genres | Add the track to every applicable genre playlist |
| Missing genre | Put it in a clearly named `Unknown Genre` playlist or report it, according to configured policy |
| Original collection | Never modify it |
| Existing personal playlists | Never modify them |
| Generated playlist prefix | `AMO -` |
| Initial operation | Dry-run only |
| Destructive changes | Require explicit confirmation |
| Execution environment | Local Windows 11 machine |
| Account access | Normal Apple Account; no developer credentials assumed |

## 6. User stories

1. As a user, I can launch the application and sign in to Apple Music manually in a visible browser.
2. As a user, I can select or navigate to Favourite Songs and have the application verify that it is the correct source.
3. As a user, I can extract all songs, including songs beyond the initially visible viewport.
4. As a user, I can inspect a local JSON/CSV export before any playlists are changed.
5. As a user, I can see all credited artists associated with each track.
6. As a user, I can see all exact genre values available for each track.
7. As a user, I can edit the exact-to-broad genre mapping.
8. As a user, I can search discovered artists, exact genres, and broad genres, inspect song counts and track lists, select or deselect items, and confirm ONLY the playlists I want created.
9. As a user, I can preview which selected playlists and tracks would be created, added or removed.
10. As a user, I can create/update only explicitly selected, AMO-owned playlists.
11. As a user, I can rerun synchronization without generating duplicates.
12. As a user, I can see a report of successes, skipped tracks, missing metadata and failures.

## 7. Functional requirements

### FR-1: Browser session

- Use Playwright with a persistent local browser profile.
- Open the official Apple Music web player.
- Authentication must be performed manually by the user.
- Never ask the user to paste their Apple password, 2FA code, cookies or session tokens into the application.
- Do not inspect or export browser cookies/local storage for authentication.
- Keep the browser profile out of version control.
- If login expires, pause and ask the user to sign in again.

### FR-2: Source verification

- The user must navigate to the Favourite Songs collection or select it through a verified UI route.
- Verify the visible page/collection identity before extraction.
- Do not assume that a normal playlist with a similar name is the Favourite Songs collection.
- Abort if the source cannot be positively identified.

### FR-3: Song extraction

For every song, collect only fields that are actually exposed through supported, visible UI data:

- Stable track identifier, if available.
- Title.
- All credited artists, if available.
- Album, if available.
- Exact genre values, if available.
- Duration, if available.
- Source collection identity.
- Any visible URL or link that can safely help identify the track.

Do not fabricate unavailable fields. Record unavailable values as null/empty and report the limitation.

Extraction must handle:
- Long lists and virtualized scrolling.
- Lazy loading.
- Duplicate rows.
- Loading delays.
- Browser navigation changes.
- Partial failures and retryable errors.

Do not rely on a single `locator('[role="row"]')` selector without inspecting the actual current DOM and validating it against visible UI content. Prefer accessible roles, labels and robust page structure. Keep selectors in one module.

### FR-4: Local data storage

- Save raw extraction to `data/favorites.json`.
- Save normalized data to `data/normalized_favorites.json`.
- Save artist groups to `data/artist_groups.json`.
- Save exact genre groups to `data/exact_genre_groups.json`.
- Save broad genre groups to `data/broad_genre_groups.json`.
- Save a synchronization manifest to `data/sync_manifest.json`.
- Write files atomically (temporary file then replace).
- Do not store passwords, cookies, access tokens or other authentication secrets.
- Include schema version and extraction timestamp.

### FR-5: Artist normalization and grouping

- Preserve original artist strings for display and audit.
- Normalize whitespace and Unicode consistently for matching.
- Use all credited artists supplied by the page's metadata.
- Do not naively split artist strings on commas, ampersands or the word `feat.` unless the UI provides a structured list or a configurable, reviewed parsing rule. Artist names can themselves contain punctuation.
- If only a single combined artist string is available, mark it as ambiguous and report it.
- Avoid merging distinct artists based solely on approximate string similarity.

### FR-6: Genre grouping

- Exact genre playlist name: `AMO - Genre - <Exact Genre>`.
- Broad genre playlist name: `AMO - Broad Genre - <Broad Category>`.
- Broad categories are defined in `config/genre_mapping.json`.
- Mapping must be case/whitespace normalized but preserve canonical display labels.
- Unknown exact genres must be reported for mapping review.
- Songs with no genre metadata must be assigned according to configurable policy: `Unknown Genre` playlist or report-only. Default: report-only until user confirms.
- A song may appear in multiple exact and broad genre playlists.
- Do not infer genre from artist or title by default.

### FR-7: User-selected playlist creation, naming and ownership

Generated names:
- `AMO - Artist - <Artist Name>`
- `AMO - Genre - <Exact Genre>`
- `AMO - Broad Genre - <Broad Category>`

Intended 8-step user workflow:
1. Scan Favourite Songs.
2. Extract artists and genres.
3. Display available artists, exact genres, and broad genres in a searchable interface with matching song counts.
4. User selects and/or deselects desired artists and genres (never auto-create all discovered groups).
5. Show selected playlist names, song counts, and per-playlist song previews.
6. Generate a dry-run preview scoped to the selected playlists (unselected artists/genres must never appear in the creation plan).
7. Obtain explicit confirmation before any future playlist-writing operation.
8. Create only the selected, manifest-tracked playlists when a supported write mechanism is available.

Maintain a local selection record (`data/playlist_selection.json`) and a local manifest containing playlist name, Apple playlist identifier if exposed, creation status, and last successful sync.

Never modify a playlist solely because its name begins with `AMO -`. Confirm ownership using a stable playlist ID recorded by this application. If IDs are unavailable, require manual user confirmation and use a conservative fallback. Never overwrite a same-named playlist of uncertain ownership.

### FR-8: Synchronization

- Compare current source membership with the previous manifest.
- Add newly favourited songs to applicable generated playlists.
- Remove songs that are no longer in Favourite Songs from AMO-owned playlists only, but only after explicit opt-in to removal synchronization.
- Reconcile artist and genre changes when metadata changes.
- Use stable track IDs where available.
- If no stable ID is exposed, use a conservative composite key and flag it as weaker matching.
- Make operations idempotent: rerunning with unchanged source data should produce no changes.
- Support partial success and resume/retry without duplicating entries.

### FR-9: Dry-run and confirmation

Default mode must be `dry_run=true`.

Preview must show:
- Source song count.
- Distinct artist count.
- Exact genre count.
- Broad genre count.
- New playlists proposed.
- Existing AMO playlists to update.
- Tracks to add.
- Tracks to remove.
- Tracks with missing/ambiguous metadata.
- Any action that cannot be safely automated.

Playlist creation and updates must require an explicit command-line confirmation, such as `--apply`, and a final summary confirmation. Removal synchronization must require a separate explicit flag, such as `--remove-stale`, plus confirmation.

### FR-10: Reports

Generate:
- `reports/organization_preview.csv`
- `reports/sync_report.csv`
- `reports/unmapped_genres.csv`
- `reports/extraction_issues.csv`

Reports should include track title, artists, genres, proposed destinations and operation status, but no sensitive authentication data.

## 8. Broad genre mapping

Create an editable JSON mapping. Initial examples only; review and expand using actual metadata:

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

Do not assume this list is exhaustive or authoritative. Unmapped genres must appear in a review report.

## 9. Non-functional requirements

- Windows 11 compatibility.
- Python 3.11 or newer, unless a dependency requires a different supported version.
- Clear modules and type hints.
- Structured logging with no secrets.
- Unit tests for grouping, mapping, normalization, manifest diffing and idempotency.
- Browser tests must use a dedicated test fixture or mocked pages where possible.
- No real playlist mutations during automated tests.
- Reasonable timeouts, retries and backoff.
- Respect Apple's terms, UI constraints and rate limits.
- Avoid aggressive parallel browser actions.
- Provide clear setup and recovery documentation.

## 10. Technical architecture

Suggested layers:

1. `browser/`: Playwright startup, persistent profile and page navigation.
2. `extraction/`: source verification and extraction from visible UI.
3. `models/`: typed song and playlist models.
4. `processing/`: artist normalization, genre mapping and grouping.
5. `storage/`: JSON persistence and manifest management.
6. `playlists/`: preview, playlist ownership and UI operations.
7. `reports/`: CSV/JSON reporting.
8. `tests/`: unit tests and safe browser fixtures.

Suggested packages:
- `playwright`
- `pydantic` (or dataclasses if keeping dependencies minimal)
- `pytest`
- `pytest-playwright` only if useful
- `rich` for readable terminal output (optional)

Do not add dependencies without a reason.

## 11. Important feasibility gate

The user's account does not have Apple Developer access. Do not design around the official Apple Music API unless the user later obtains a valid developer token.

The default prototype is browser automation through the official Apple Music web player. However, browser automation may not expose all metadata or stable identifiers. The implementation must first run a **read-only feasibility spike** to determine whether the web UI provides:
- A reliable way to access Favourite Songs.
- Complete list extraction.
- Stable track identity.
- All credited artists.
- Genre metadata.
- A reliable, user-visible way to create and populate playlists.

If any required field/action is not available through supported visible UI, stop and report the limitation. Do not silently switch to undocumented private endpoints, scrape hidden application APIs, extract cookies/tokens, or bypass access controls. Present safe alternatives for user approval.

## 12. Acceptance criteria

The project is ready for its first safe release when:

1. User can open Apple Music and sign in manually.
2. Application verifies Favourite Songs before reading it.
3. Read-only extraction captures all visible collection tracks and can demonstrate pagination/scroll completion.
4. Extraction output is inspectable and records missing fields.
5. Artist grouping assigns each song to every structured credited artist.
6. Exact genre grouping works for all extracted genres.
7. Broad genre grouping follows the editable mapping.
8. Unit tests cover multi-artist, multi-genre, missing metadata and duplicate cases.
9. User can search, preview songs, select/deselect artists and exact/broad genres, and persist an explicit playlist selection (`data/playlist_selection.json`).
10. Dry-run preview accurately describes ONLY the user-selected playlists (unselected artists/genres are excluded).
11. No playlist is modified without explicit selection, `--apply`, and confirmation.
12. Only selected, manifest-owned playlists are updated.
13. Repeated dry-runs on unchanged data produce no proposed changes after a successful sync.
14. The original Favourite Songs collection and unrelated playlists remain untouched.

## 13. Delivery expectations

The coding agent must:
- Inspect the current repository before editing.
- Create a concise implementation plan.
- Implement in small phases.
- Run tests after each phase.
- Update README and setup instructions.
- Explain any feasibility limitation early.
- Never claim the integration works without testing it against the actual visible UI.
- Never invent Apple Music selectors, metadata fields or API capabilities.
