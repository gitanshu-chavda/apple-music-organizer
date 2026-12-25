# Security & Privacy Policy

## Design Commitments

Apple Music Favourite Songs Organizer (AMO) is a **local-only, user-supervised** tool built with strict security boundaries:

1. **No credential handling:** AMO never asks for, reads, logs, or stores Apple Account passwords, 2FA codes, cookies, bearer tokens, or browser local storage.
2. **Manual authentication:** Users sign in directly inside a visible Playwright-controlled Chromium window pointing to the official `https://music.apple.com/` web player.
3. **No undocumented APIs:** AMO does not intercept hidden network calls, reverse-engineer Apple endpoints, or bypass DRM/access controls.
4. **Read-first safety:** Extraction is read-only. Future mutation features require explicit opt-in flags (`--apply`, `--remove-stale`) and interactive confirmation, and operate only on manifest-verified AMO-owned playlists.
5. **Local data isolation:** `.gitignore` excludes `browser_profile/`, `data/*.json`, `reports/*` (except `.gitkeep`), and common secret files (`.env*`, `*.p8`, `*.pem`, `*.key`).

## Sensitive Local Directories

Do **not** share, zip, or upload these directories from your machine:

- `browser_profile/` — contains your live Chromium session state.
- `data/*.json` — contains your extracted Apple Music library metadata.
- `reports/*` — may contain track titles, artists, or UI snapshots from your personal library.

## Reporting a Vulnerability or Privacy Leak

If you discover a security issue, unsafe selector/mutation path, or accidental data exposure:

1. Do **not** open a public issue containing personal library data, tokens, or browser profiles.
2. Report it privately to the repository maintainer (via GitHub Security Advisories once published on GitHub).
3. Include minimal reproduction steps using synthetic data.

## Supported Versions

This project is currently in **Pre-Alpha (Phase 0)**. No production release is supported yet.
