# Remaining work

Desktop priority: finish stabilization and standards work, then release 1.0. Browser/cloud work does not block desktop maintenance mode.

## Implemented for 0.7.0 validation
- #2: Page goals, manually entered or explicitly estimated using configurable words per page. Native editor pagination is not inferred.
- #3: Start on successful file selection; editable goals and mode without resetting progress.
- #4: Ten local recent file paths, Browse, disable and clear controls; never shared.
- #5: Negative-count completion covered in UI tests. Original report not reproduced from negativity alone; final-read failures now offer explicit last-count completion. Keep issue open until the reporter verifies.
- #6: Copy button wording.
- #7: Default Writing label omitted from text summaries; Revision retained.

## Next
- Validate 0.14.1 document protection: nonrecursive cleanup, no-overwrite exports, linked storage refusal and update collisions. No manuscript content is copied or persisted by this hardening.
- Validate #9 implemented in 0.14.0: delete one completed/interrupted history session, with confirmation and refreshed totals.
- Validate #10 implemented in 0.15.0: History → Weekly recap for the last 7 days, with copy and share image.
- Validate #8 fixed in 0.13.1: active mode switches apply and restore mode-specific goals without resetting progress.
- Validate #11 implemented in 0.13.0: History and Settings open as separate windows from the hamburger menu.
- Validate 0.12.0 per-mode metric selections, defaults, copied/image summaries and preference backup/restore. User-requested customization is implemented for the 12 available saved-file metrics; keyboard-event metrics require a separate tracking design and are not promised.
- Validate the new flow on a real writing session, including negative-count completion.
- Validate 0.8.0 revision metrics: cumulative word additions/removals between observed saves; no stored content. Movement and punctuation-only changes are intentionally not counted.

## First priority after desktop 1.0
- Build a separate WriteWatch Chrome extension for #1. First prototype: Google Docs stays open with its word counter visible; observe that counter for sessions, goals, history and copied summaries.
- Verify that whole-document counts can be distinguished from selected-text counts, and handle hidden counters, navigation, reloads and multiple tabs without false deltas.
- No Drive API or Google Cloud setup planned for the counter prototype. Do not promise reliable support until tested against the live editor.
- Desktop maintenance and browser development remain separate. Tablet support is not implied by a desktop Chrome extension.


## Before a public release
- Publish only from tagged CI builds; separate untested OS/formats and label them according to release standards.
- Implemented in 0.11.2: canonical platform/architecture names, grouped download links and complete checksums, with identical legacy aliases for updater compatibility.
- Validate 0.10.0 update channels, persistent daily cadence and installation-type policies on actual desktops; automated coverage is in place.
- Validate 0.11.0 storage migration and retention on actual desktops. Export/import/deletion, data-folder access, diagnostics, migration and automatic updater-file cleanup are implemented.
- Verify repository-level private reporting, secret scanning, push protection and dependency alerts with administrator access. Weekly grouped Dependabot checks, SECURITY.md and complete-release validation are implemented in 0.11.1; server-side security settings remain unverified.
- Confirm each main-release format and its upgrade path on actual hardware or a real VM.

At Joseph’s request, successful versioned main pushes now publish testing prereleases so testing can continue between development sessions. These are not claims of hands-on platform validation. Stable 1.0 publication still requires the checks above.
