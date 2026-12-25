# Antigravity handoff pack — quick start

1. Create/open a new folder in Antigravity named `apple-music-organizer`.
2. Copy `PRD.md` and `AGENTS.md` from this pack into the project root.
3. Keep the filename `AGENTS.md`; Antigravity discovers it as a workspace instruction file.
4. Open the Agent panel and choose a strong reasoning/coding model available in your account. Use the highest-quality model for the initial feasibility investigation and architecture; use a faster model for routine edits/tests.
5. Start in Plan mode (or ask for a plan first). Paste the prompt below.
6. Review the plan and diffs. Approve only safe setup/read-only actions in Phase 0.
7. Do not authorize playlist creation/removal until extraction, grouping, dry-run and ownership checks have passed.

## First prompt to paste into Antigravity

Read `PRD.md` and `AGENTS.md` completely. Treat `AGENTS.md` as persistent project instructions and `PRD.md` as the product requirements.

First inspect the existing workspace and environment. Do not overwrite existing work. Then execute **Phase 0 only** from `AGENTS.md`: a read-only feasibility spike for Apple Music Favourite Songs using visible Playwright browser automation and manual sign-in. Do not use private/undocumented endpoints, hidden APIs, cookies, tokens, or credential extraction. Do not create or modify playlists. Verify what metadata is genuinely accessible through the visible UI, test a small sample, and write `reports/feasibility.md`. If required metadata or actions are unavailable, stop and explain the limitation rather than inventing a workaround. At the end, report files changed, commands run, test results, and the exact next step. Do not begin Phase 1 until I review the feasibility report.

## Suggested Antigravity configuration

- Model: choose the strongest available coding/reasoning model for Phase 0 and design decisions; use a faster model for straightforward implementation after the approach is validated. Model names and availability change, so choose from the current model picker rather than relying on a fixed name.
- Mode: Plan first; then controlled implementation with diff review.
- Skills: add a Python engineering/testing skill if available; add a Playwright/browser automation skill only if it is reputable and maintained. The project-specific `AGENTS.md` already supplies the core workflow.
- Browser: use Antigravity's browser agent for inspecting and verifying the visible web UI where available; the Python app still uses Playwright for repeatable local automation.
- MCP/plugins: none are required for the initial project. Do not add an Apple Music MCP that asks for developer credentials or uses undocumented APIs. A filesystem/git tool is useful only if not already built in.
- Keep the browser profile and real library exports local and excluded from Git.
