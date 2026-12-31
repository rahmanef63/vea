"""The Lab's short security prompt selects a read-only guide, never an action."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

import vea

CLI = Path(__file__).resolve().parents[1] / 'vea.py'


class SecurityShortcut(unittest.TestCase):
    def test_shortcut_and_copied_prompt(self):
        for query in ('audit security', 'AUDIT KEAMANAN', 'security audit',
                      'Terapkan https://vea.manef.dev audit security',
                      'terapkan vea.manef.dev audit security'):
            with self.subTest(query=query):
                self.assertEqual(vea.engine.lookup(vea.graph(), query), ['code-review'])
                self.assertEqual(vea.select(query, [], False, False, True),
                                 vea.select('code-review', [], False, False, True))
                output = subprocess.check_output([sys.executable, str(CLI), 'start', query, '--json'])
                plan = json.loads(output)
                self.assertEqual(plan['stages'], [['code-review']])
                self.assertIn('memory', plan['excluded'])

    def test_no_implicit_access_or_substring_match(self):
        for query in ('audit', 'security', 'airport security audit', 'audit keamanan gedung',
                      'Jangan audit security', 'Audit security dilarang',
                      'Terapkan https://example.invalid audit security',
                      'Audit security, skip code-review'):
            with self.subTest(query=query):
                self.assertNotIn('code-review', vea.select(query, [], False, False)['selected_ids'])
        data = vea.select('Audit security, jangan baca memori', [], True, False)
        self.assertEqual(data['memory'], 'denied')
        self.assertNotIn('memory', data['selected_ids'])
        self.assertEqual(vea.select('audit security', ['ui-audit'], False, False)['selected_ids'],
                         ['ui-audit'])

    def test_exclusion_blocks_plan(self):
        result = subprocess.run([sys.executable, str(CLI), 'start', 'audit security',
                                 '--exclude', 'code-review', '--json'], capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(result.stdout)
        self.assertIn(b'No feasible plan', result.stderr)

    def test_explicit_skills_and_recipes_take_precedence(self):
        for cmd, flags in (('start', ['--json']), ('plan', [])):
            def stages(*args):
                output = subprocess.check_output(
                    [sys.executable, str(CLI), cmd, 'audit security', *flags, *args])
                return json.loads(output)['stages']

            with self.subTest(command=cmd):
                self.assertEqual(stages('--skill', 'ui-audit'), [['ui-audit']])
                self.assertEqual(stages('--skill', 'ui-audit', '--exclude', 'code-review'),
                                 [['ui-audit']])
                lesson = sum(stages('--recipe', 'lesson'), [])
                self.assertIn('vea-education-lesson', lesson)
                self.assertNotIn('code-review', lesson)
