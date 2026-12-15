# Handoff

WriteWatch is a local desktop writing-session tracker (Python + PySide6) for Windows, Linux and macOS. It reads a saved document, keeps only aggregate counts, and shares summaries on request. Standards: JPLuker/InternalDesignGuidelines.

## Rules box
- Joseph runs releases himself. A push to `main` publishes a testing prerelease (build.yml `release` job), so work for 0.15.0 sits on branch `prep-1.0` until he says to merge.
- Every project keeps its current look (Aurora Glass here). Ask before any visual rework.
- No document names, paths or text in history, summaries, images or backups.

## Where we are (2026-12-15)
- Branch `prep-1.0`, version 0.15.0, based on `main` f90873b (0.14.1).
- Added #10 weekly recap: `writewatch/recap.py` (`weekly()`, `streak()`, `WeeklyRecap.rows()/summary()`), `RecapDialog`, `WeekChart`, `recap_card()` and `save_png()` in `writewatch/app.py`. History totals line now uses `recap.weekly()` and reads "Last 7 days".
- Settings → About → Report an issue opens the GitHub issue chooser (`ISSUES_URL`).
- Python dependencies updated to Dependabot #15's versions.
- Issue templates, README Support section, TESTING.md, THINGS-LEARNED.md added.
- Verified locally (Linux offscreen, PySide6 6.12.0, Qt libs from build.yml installed with Joseph's yes): full suite 133 tests OK (1 Windows-only skip). New: `tests/test_recap.py`, `tests/test_simulated_session.py`, `tests/test_docs.py`.
- Screens checked by eye in light and dark: recap dialog, empty week, share image, History, About. Two layout fixes made (empty dialog height, stat cells top-aligned).
- Version stays 0.15.0 for fixes on this branch: 0.15.0 is unreleased, and VERSIONING says one release = one bump, no skipped numbers.
- **Not yet verified:** PySide6 6.12.1 on this branch (CI runs it after merge); Windows and macOS by a person.

## Next (Claude)
1. Merge to `main` when Joseph says (publishes testing build 0.15.0), then confirm CI is green on all four OSes.
2. Close #10 with the closing message once the fix is on `main`.

## Next (Joseph)
- Final checks in TESTING.md on Windows and Lappy.
- Pick a license (MAINTENANCE.md 1.1; MIT is the default suggestion). README says no license is granted today.
- Dependabot #12 updates the Actions in the release workflow (all four builds green on its PR); merging it is his call.
- 1.0 checklist items needing admin access: private vulnerability reporting, secret scanning, push protection; landing page.
