# Testing

What automated checks can't see, and who checked it by hand. Only the current build's checks are listed (at most 15).

## 0.15.0: final checks for Joseph

Install the 0.15.0 testing build over 0.14.1 on each machine; don't uninstall first.

1. **Windows upgrade:** run the 0.15.0 Setup over 0.14.1. History, theme and metric choices are still there.
2. **Lappy (elementary OS) upgrade:** update the AppImage from inside 0.14.1 (Settings → Updates → Testing), then install the 0.15.0 `.deb` over the old one. History survives both.
3. **Real writing session:** in your own editor, write, save a few times, Pause, save during the pause, Resume, save, Done. The net words match what you added after the pause was excluded.
4. **Negative count (#5):** cut a paragraph in a Writing session and press Done. It finishes and saves.
5. **Switch modes mid-session (#8):** switch Writing → Revision → Writing. Each mode's goal comes back and progress doesn't reset.
6. **Metrics (0.12):** in Settings → Metrics…, turn off a couple of Writing metrics. The live session, its history review and the copied summary all follow.
7. **History and Settings windows (#11):** both open from the menu as their own windows; Escape closes them.
8. **Delete one session (#9):** delete one history row; the totals line and streak update.
9. **Weekly recap (#10):** History → Weekly recap. The bars and totals match your week. Copy pastes cleanly into your writers group; Save image opens and looks right in light and dark.
10. **No overwrite (0.14.1):** save a share image, then save again with the same name. WriteWatch refuses and the first file is untouched.

## Checked without a person

- Logic for sessions, metrics, backups, deletion and the weekly recap: `tests/test_simulated_session.py`, `tests/test_recap.py`, plus the existing suite.
- 0.15.0 screens (recap dialog, empty week, share image, History totals line, About): full suite (133 tests) passed on Linux offscreen with PySide6 6.12.0, and Claude looked at screenshots in light and dark on 2026-12-15, including a week with very large numbers. Fixed from that look: the empty recap opened as a tall blank window, and a wrapped stat pushed its neighbour out of line. PySide6 6.12.1 (the new pin) is covered by CI once built.
- macOS builds: built and launched by CI only. No person has run them (untested release rule).

## Confirmed by Joseph

_Nothing yet for 0.12.0–0.15.0._
