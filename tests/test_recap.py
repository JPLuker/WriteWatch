"""Weekly recap (#10): logic runs without Qt; the dialog/image tests need PySide6."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from datetime import date, datetime, timedelta
import unittest

from writewatch.core import Session
from writewatch.recap import weekly, streak, duration

TODAY = date(2026, 12, 15)  # Tuesday; tests never depend on the real date


def made(day_offset, mode='Writing', seconds=600, net=100, status='done', goal=0,
         added=None, removed=None, revision_metrics=True, hour=9):
    day = TODAY - timedelta(days=day_offset)
    session = Session.new(mode, goal)
    session.started = datetime(day.year, day.month, day.day, hour, 0).astimezone().isoformat()
    session.seconds, session.net, session.status = seconds, net, status
    session.revision_metrics = revision_metrics
    session.added = max(net, 0) if added is None else added
    session.removed = max(-net, 0) if removed is None else removed
    return session


class RecapLogicTests(unittest.TestCase):
    def test_window_is_last_seven_days_inclusive(self):
        sessions = [made(0), made(6), made(7, net=50), made(13, net=25), made(14, net=999)]
        recap = weekly(sessions, TODAY)
        self.assertEqual((recap.start, recap.end), (date(2026, 12, 9), TODAY))
        self.assertEqual(recap.sessions, 2)
        self.assertEqual(recap.net, 200)
        self.assertEqual(recap.previous_sessions, 2)
        self.assertEqual(recap.previous_net, 75)  # day 14 is outside both windows
        self.assertEqual([d.day for d in recap.days][0], date(2026, 12, 9))
        self.assertEqual([d.sessions for d in recap.days], [1, 0, 0, 0, 0, 0, 1])

    def test_totals_goals_best_day_and_longest(self):
        sessions = [made(0, seconds=1800, net=300, goal=200), made(0, seconds=600, net=-40, goal=500),
                    made(2, seconds=3900, net=900, mode='Revision', goal=30), made(4, status='interrupted', net=10)]
        recap = weekly(sessions, TODAY)
        self.assertEqual((recap.sessions, recap.completed, recap.interrupted), (4, 3, 1))
        self.assertEqual(recap.active_days, 3)
        self.assertEqual((recap.goals_set, recap.goals_reached), (3, 2))
        self.assertEqual(recap.best_day.day, TODAY - timedelta(days=2))
        rows = dict(recap.rows())
        self.assertEqual(rows['Sessions'], '4 on 3 days')
        self.assertEqual(rows['Session time'], '1h 55m')
        self.assertEqual(rows['Net words'], '+1,170')
        self.assertEqual(rows['Goals reached'], '2 of 3')
        self.assertEqual(rows['Longest session'], '1h 05m')
        self.assertTrue(rows['Best day'].startswith((TODAY - timedelta(days=2)).strftime('%A')))
        self.assertEqual(rows['Words added'], '1,210')
        self.assertEqual(rows['Words removed'], '40')

    def test_comparison_with_previous_week(self):
        recap = weekly([made(1, seconds=1200, net=500), made(8, seconds=3000, net=200)], TODAY)
        self.assertEqual(dict(recap.rows())['Vs. previous 7 days'], '-30m · +300 net words')

    def test_empty_week_has_no_invented_values(self):
        recap = weekly([made(9)], TODAY)
        self.assertEqual(recap.rows(), [])
        self.assertIsNone(recap.best_day)
        self.assertIn('No sessions in these 7 days', recap.summary())
        self.assertNotIn('net words', recap.summary())

    def test_old_sessions_do_not_undercount_additions(self):
        recap = weekly([made(0), made(1, revision_metrics=False)], TODAY)
        rows = dict(recap.rows())
        self.assertNotIn('Words added', rows)
        self.assertNotIn('Words removed', rows)

    def test_respects_metric_preferences_across_modes(self):
        prefs = {'Writing': ['time', 'net', 'goal'], 'Revision': ['net', 'goal']}
        recap = weekly([made(0, goal=10), made(1, net=40)], TODAY, lambda mode: prefs[mode])
        rows = dict(recap.rows())
        self.assertNotIn('Session time', rows)
        self.assertNotIn('Longest session', rows)
        self.assertNotIn('Words added', rows)
        self.assertEqual(rows['Net words'], '+140')
        self.assertEqual(rows['Vs. previous 7 days'], '+140 net words')
        self.assertEqual(recap.chart_key, 'net')
        prefs = {'Writing': [], 'Revision': []}
        recap = weekly([made(0), made(1)], TODAY, lambda mode: prefs[mode])
        self.assertEqual(recap.chart_key, 'sessions')
        self.assertEqual(dict(recap.rows())['Vs. previous 7 days'], '+2 sessions')

    def test_single_active_day_has_no_best_day_row(self):
        rows = dict(weekly([made(0), made(0)], TODAY).rows())
        self.assertNotIn('Best day', rows)
        self.assertEqual(rows['Sessions'], '2 on 1 day')

    def test_streak_counts_completed_days_through_yesterday(self):
        sessions = [made(1), made(2), made(3, status='interrupted'), made(4)]
        self.assertEqual(streak(sessions, TODAY), 2)
        self.assertEqual(streak(sessions + [made(0)], TODAY), 3)
        self.assertEqual(streak([made(2)], TODAY), 0)

    def test_summary_has_no_document_details(self):
        recap = weekly([made(0)], TODAY)
        text = recap.summary()
        self.assertTrue(text.startswith('WriteWatch · My week\nDec 9 – Dec 15, 2026'))
        self.assertTrue(text.endswith('#WriteWatch'))

    def test_duration_format(self):
        self.assertEqual(duration(59), '0m')
        self.assertEqual(duration(600), '10m')
        self.assertEqual(duration(3900), '1h 05m')


try:
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QCoreApplication, QEvent
    QT = True
except ImportError:  # pragma: no cover - local hosts without Qt system libraries
    QT = False


@unittest.skipUnless(QT, 'PySide6 GUI libraries unavailable')
class RecapUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self):
        for widget in self.app.topLevelWidgets():
            widget.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def test_dialog_copy_and_image(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        from writewatch.app import RecapDialog, recap_card
        recap = weekly([made(0, seconds=1800, net=300), made(3, net=-20)], TODAY)
        dialog = RecapDialog(recap)
        self.assertIsNotNone(dialog.chart)
        self.assertTrue(dialog.copy.isEnabled())
        dialog.copy.click()
        self.assertEqual(QApplication.clipboard().text(), recap.summary())
        self.assertEqual(dialog.copy.text(), 'Copied')
        image = recap_card(recap).toImage()
        self.assertEqual((image.width(), image.height()), (1200, 720))
        with tempfile.TemporaryDirectory() as d:
            existing = Path(d) / 'week.png'
            existing.write_bytes(b'WRITER CONTENT')
            with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(existing), '')), \
                    patch.object(QMessageBox, 'warning') as warning:
                dialog.save_image()
                warning.assert_called_once()
            self.assertEqual(existing.read_bytes(), b'WRITER CONTENT')
            fresh = Path(d) / 'new-week'
            with patch.object(QFileDialog, 'getSaveFileName', return_value=(str(fresh), '')):
                dialog.save_image()
            self.assertTrue((Path(d) / 'new-week.png').read_bytes().startswith(b'\x89PNG'))
        dialog.close()

    def test_empty_week_disables_sharing(self):
        from writewatch.app import RecapDialog, recap_card
        dialog = RecapDialog(weekly([], TODAY))
        self.assertIsNone(dialog.chart)
        self.assertFalse(dialog.copy.isEnabled())
        self.assertFalse(dialog.save.isEnabled())
        self.assertFalse(recap_card(weekly([], TODAY)).isNull())
        full = RecapDialog(weekly([made(0), made(2)], TODAY))
        self.assertLess(dialog.height(), full.height() - 200)  # no tall blank window
        full.close()
        dialog.close()

    def test_history_button_opens_recap_from_real_store(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from writewatch.app import Window, RecapDialog
        from writewatch.core import Store
        with tempfile.TemporaryDirectory() as d:
            store = Store(Path(d) / 'history.sqlite3')
            window = Window(store)
            window.timer.stop()
            self.assertFalse(window.recap_button.isEnabled())
            session = Session.new('Writing', 0)
            session.status, session.net, session.seconds = 'done', 250, 900
            store.save(session)
            window.refresh_history()
            self.assertTrue(window.recap_button.isEnabled())
            self.assertIn('Last 7 days: 1 session · 15m · +250 net words', window.totals.text())
            shown = []
            with patch.object(RecapDialog, 'exec', lambda self: shown.append(self.recap) or 0):
                window.recap_button.click()
            self.assertEqual(shown[0].sessions, 1)
            self.assertEqual(shown[0].net, 250)
            window.close()
            store.close()


    def test_report_issue_opens_public_issue_chooser(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from writewatch.app import Window, ISSUES_URL
        from writewatch.core import Store
        with tempfile.TemporaryDirectory() as d:
            store = Store(Path(d) / 'history.sqlite3')
            window = Window(store)
            window.timer.stop()
            with patch('writewatch.app.QDesktopServices.openUrl') as opened:
                window.report_issue()
            self.assertEqual(opened.call_args[0][0].toString(), ISSUES_URL)
            window.close()
            store.close()


if __name__ == '__main__':
    unittest.main()
