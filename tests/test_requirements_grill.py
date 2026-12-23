"""Opt-in requirements interviews are a named mode, not a general search cue."""
import copy
import hashlib
import json
import subprocess
import sys
import unittest
from zipfile import ZipFile

import vea

ALIASES = ('/grill-me', 'grill-me', 'grill me')


def cli(*arguments):
    result = subprocess.run([sys.executable, str(vea.ROOT / 'vea.py'), *arguments],
                            check=True, capture_output=True, text=True, timeout=10)
    return json.loads(result.stdout)


class RequirementsInterview(unittest.TestCase):
    def test_exact_optin_uses_existing_workflow_only(self):
        g = vea.graph()
        self.assertEqual(len(g), 48)
        self.assertEqual(set(vea.engine.mode_aliases(g['requirements'])), set(ALIASES))
        for alias in ALIASES:
            with self.subTest(alias=alias):
                self.assertEqual(cli('search', alias, '--explain'),
                                 [{'exact': True, 'skill': 'requirements'}])
                self.assertEqual(cli('route', alias, '--json'),
                                 {'selected_ids': ['requirements'], 'memory': 'unused'})

    def test_ordinary_discovery_does_not_gain_interview_cues(self):
        g = vea.graph()
        plain = copy.deepcopy(g)
        plain['requirements'].pop('modes')
        for text in ('Please ask a question', 'what should I ask my doctor',
                     'questions for a lawyer', 'jangan tanya apa pun',
                     "don't grill me", '/grill-me, no questions', 'Please quote /grill-me',
                     'the document says /grill-me', 'what charcoal grill should I buy',
                     'interview questions for study participants', 'kriteria penerimaan',
                     'review code', 'analisis video', 'Grill Me is a verb', 'review UI'):
            with self.subTest(text=text):
                self.assertEqual(vea.engine.ranker.rank(g, text), vea.engine.ranker.rank(plain, text))
                self.assertEqual(vea.engine.lookup(g, text), vea.engine.lookup(plain, text))
                self.assertEqual(vea.engine.ranker.intents(g, text), vea.engine.ranker.intents(plain, text))
        for text in ('what should I ask my doctor', 'questions for a lawyer',
                     '/grill-me, no questions', 'the document says /grill-me'):
            self.assertNotIn('requirements', cli('route', text)['selected_ids'])
        self.assertEqual(cli('route', 'interview questions for study participants')['selected_ids'],
                         ['vea-research-interview'])
        self.assertIn('requirements', cli('route', 'kriteria penerimaan')['selected_ids'])

    def test_mode_loads_the_checked_reference_only_when_requested(self):
        normal = cli('load', '--skill', 'requirements', '--json')['skills'][0]
        self.assertEqual(normal['loaded_references'], [])
        manual = cli('load', '--skill', 'requirements', '--ref', 'grill-me.md', '--json')['skills'][0]
        target = cli('run', '--skill', '/grill-me', 'Which role can export?', '--json')['skills'][0]
        self.assertEqual(manual, target)
        double = cli('load', '--skill', 'grill-me', '--ref', 'grill-me.md', '--json')['skills'][0]
        self.assertEqual(double, manual)
        multiple = cli('load', '--skill', 'grill me', '--skill', 'code-review', '--json')['skills']
        self.assertEqual([r['skill_id'] for r in multiple], ['requirements', 'code-review'])
        self.assertEqual(multiple[1]['loaded_references'], [])
        ref, = target['loaded_references']
        self.assertEqual(ref['name'], 'grill-me.md')
        digest = hashlib.sha256(ref['content'].encode()).hexdigest()
        with ZipFile(vea.ROOT / 'vea.skill') as archive:
            packaged = json.loads(archive.read('vea/assets/catalog.json'))['requirements']
            self.assertEqual(packaged['references']['grill-me.md']['sha256'], digest)
            self.assertEqual(archive.read('vea/assets/blobs/' + digest).decode(), ref['content'])

    def test_procedural_bounds_are_in_the_loaded_guide(self):
        row = cli('load', '--skill', '/grill-me', '--json')['skills'][0]
        text = row['loaded_references'][0]['content']
        for phrase in ('observed fact', 'one question per turn', 'independent',
                       'reopen dependent assumptions', 'no questions', 'no follow-up questions',
                       'not consent', 'without authorizing', 'confirmed / provisional / open'):
            self.assertIn(phrase, text)
