"""A simulated week of real use across 0.12-0.15 features, without Qt.

Drives the production Tracker/Store/metrics/backup/recap code against real
files on disk with a fake clock: writing in a Fade In file, revising a
Markdown draft, pausing with edits saved during the pause, backup and
restore, deleting one session, and the weekly recap.
"""
from dataclasses import asdict
from datetime import date, datetime, timedelta
import json
import os
from pathlib import Path
import tempfile
import unittest

from writewatch.core import Store, Tracker
from writewatch import data, metrics
from writewatch.protection import write_new
from writewatch.recap import weekly
from tests.test_core import write_script

PRIVATE = 'Zanzibar'  # a word that must never reach history, summaries or backups


class SimulatedSessionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.now = 0.0
        self.saves = 0

    def tearDown(self):
        self.temp.cleanup()

    def clock(self):
        return self.now

    def advance(self, seconds, tracker):
        # The app ticks every 2 seconds; a gap over 30 s counts as a suspension.
        for _ in range(int(seconds // 2)):
            self.now += 2
            tracker.tick()

    def save(self, path, writer, text):
        writer(path, text)
        self.saves += 1
        os.utime(path, ns=(10**18 + self.saves, 10**18 + self.saves))

    def test_week_of_sessions(self):
        script = self.root / 'my-secret-pilot.fadein'
        draft = self.root / 'draft.md'
        markdown = lambda path, text: path.write_text(text, encoding='utf-8')
        self.save(script, write_script, f'{PRIVATE} opens the door.')
        store = Store(self.root / 'data' / 'history.sqlite3')

        # Writing session: three saves, a pause with an excluded edit, then two more saves.
        t = Tracker(script, 'Writing', 20, self.clock)
        self.advance(300, t)
        self.save(script, write_script, f'{PRIVATE} opens the door. Rain hits the window.')
        t.observe()
        self.advance(300, t)
        self.save(script, write_script, f'{PRIVATE} opens the door. Rain hits the window hard tonight.')
        t.observe()
        t.pause()
        self.advance(600, t)
        self.save(script, write_script, f'{PRIVATE} opens the door. Rain hits the window hard tonight. Ten paused words added here never count at all okay.')
        t.resume()
        self.advance(240, t)
        self.save(script, write_script, f'{PRIVATE} opens the door. Rain hits the window hard tonight. Ten paused words added here never count at all okay. Thunder.')
        t.observe()
        writing = t.finish()
        self.assertEqual(writing.status, 'done')
        self.assertEqual(int(writing.seconds), 840)  # 300 + 300 + 240; the pause is excluded
        self.assertEqual(writing.net, 7)  # 4 + 2 before the pause, 1 after; 10 paused words excluded
        self.assertEqual((writing.added, writing.removed), (7, 0))
        self.assertEqual(writing.saves, 3)
        self.assertEqual(writing.goal_result, '35% of goal')
        store.save(writing)

        # Revision session on Markdown: cut a paragraph, rewrite a line.
        self.save(draft, markdown, '# Act one\n\nShe waits. She waits longer. The phone rings twice.\n\nOld scene to cut entirely now.\n')
        r = Tracker(draft, 'Revision', 15, self.clock)
        self.advance(600, r)
        self.save(draft, markdown, '# Act one\n\nShe waits. The phone rings.\n')
        r.observe()
        self.advance(400, r)
        self.save(draft, markdown, '# Act one\n\nShe waits by the window. The phone rings.\n')
        r.observe()
        revision = r.finish()
        self.assertEqual((revision.added, revision.removed), (3, 10))
        self.assertEqual(revision.net, -7)
        self.assertEqual(revision.goal_result, 'Goal reached')  # 16m 40s of a 15-minute goal
        store.save(revision)

        # Every one of the 12 metrics renders for a revision session, and nothing private leaks.
        every = list(metrics.CATALOG)
        rows = dict((key, value) for key, _, value in metrics.rows(revision, every))
        self.assertEqual(rows['changes'], '13')
        self.assertEqual(rows['removed_share'], '76.9%')
        self.assertEqual(rows['observations'], '2')
        self.assertNotIn('pages', rows)  # no page goal, so no invented pages
        for text in (metrics.summary(writing, every), metrics.summary(revision, every)):
            self.assertNotIn(PRIVATE, text)
            self.assertNotIn('pilot', text)
        self.assertNotIn(PRIVATE.encode(), store.path.read_bytes())
        self.assertNotIn(b'my-secret-pilot', store.path.read_bytes())

        # Backup, refuse overwrite, restore into a fresh profile.
        payload = data.backup_payload(store, {'theme': 'System', 'ambient': True, 'remember': True,
                                              'recents': [], 'automatic_updates': True,
                                              'metrics': {'Writing': ['time', 'net'], 'Revision': every}})
        backup = self.root / 'backup.json'
        data.write_backup(backup, payload)
        with self.assertRaises(FileExistsError):
            data.write_backup(backup, payload)
        self.assertNotIn(PRIVATE, backup.read_text(encoding='utf-8'))
        fresh = Store(self.root / 'fresh' / 'history.sqlite3')
        self.assertEqual(data.merge_sessions(fresh, data.read_backup(backup)), 2)
        self.assertEqual(data.merge_sessions(fresh, data.read_backup(backup)), 0)  # no duplicates
        self.assertEqual({s.id for s in fresh.history()}, {writing.id, revision.id})
        self.assertEqual(data.read_backup(backup)['settings']['metrics']['Writing'], ['time', 'net'])

        # Delete one session; the recap and totals follow.
        self.assertTrue(fresh.delete_session(revision.id))
        today = datetime.fromisoformat(writing.started).astimezone().date()
        recap = weekly(fresh.history(), today)
        self.assertEqual((recap.sessions, recap.net, recap.goals_set, recap.goals_reached), (1, 7, 1, 0))
        recap = weekly(store.history(), today)
        self.assertEqual(recap.sessions, 2)
        self.assertEqual(dict(recap.rows())['Words removed'], '10')
        self.assertNotIn(PRIVATE, recap.summary())

        # Deleting all app data keeps a document that was saved inside the data folder.
        inside = store.path.parent / 'notes.md'
        inside.write_text(PRIVATE, encoding='utf-8')
        store.close()
        fresh.close()
        data.delete_owned_data(store.path.parent)
        self.assertFalse(store.path.exists())
        self.assertEqual(inside.read_text(encoding='utf-8'), PRIVATE)
        self.assertTrue(script.exists() and draft.exists())

    def test_share_image_export_never_overwrites(self):
        target = self.root / 'card.png'
        write_new(target, b'first')
        with self.assertRaises(FileExistsError):
            write_new(target, b'second')
        self.assertEqual(target.read_bytes(), b'first')


if __name__ == '__main__':
    unittest.main()
