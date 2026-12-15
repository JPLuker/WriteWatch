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
- Verified locally: every test that doesn't need the Qt GUI libraries (73 run; the 10 Qt-module failures are the sandbox missing libEGL, not code). New: `tests/test_recap.py`, `tests/test_simulated_session.py`, `tests/test_docs.py`.
- **Not yet verified:** the Qt UI tests on this branch, and the new screens by eye.

## Next (Claude)
1. Run the full suite with the Qt GUI libraries and look at screenshots of the recap dialog, share image and History in light and dark.
2. Fix anything found; then merge to `main` when Joseph says (publishes testing build 0.15.0).
3. Close #10 with the closing message once the fix is on `main`.

## Next (Joseph)
- Final checks in TESTING.md on Windows and Lappy.
- Pick a license (MAINTENANCE.md 1.1; MIT is the default suggestion). README says no license is granted today.
- Dependabot #12 updates the Actions in the release workflow (all four builds green on its PR); merging it is his call.
- 1.0 checklist items needing admin access: private vulnerability reporting, secret scanning, push protection; landing page.
