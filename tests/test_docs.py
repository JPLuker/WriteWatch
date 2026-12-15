"""Keep the hand-test list short and the changelog in step with the version."""
from pathlib import Path
import re
import unittest

from writewatch import __version__

ROOT = Path(__file__).resolve().parents[1]


class DocsTests(unittest.TestCase):
    def test_test_list_is_this_build_only_and_short(self):
        text = (ROOT / 'TESTING.md').read_text(encoding='utf-8')
        sections = re.findall(r'^## (\d+\.\d+\.\d+): final checks', text, flags=re.M)
        self.assertEqual(sections, [__version__])
        checks = text.split('## Checked without a person')[0]
        self.assertLessEqual(len(re.findall(r'^\d+\. ', checks, flags=re.M)), 15)

    def test_changelog_has_current_version(self):
        text = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
        released = re.findall(r'^## \[(\d+\.\d+\.\d+)\]', text, flags=re.M)
        self.assertEqual(released[0], __version__)
