"""Regression tests for one public ID resolution source."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import vea
import vea_engine as engine
import vea_mcp as mcp

ROOT = Path(__file__).resolve().parents[1]


def short_name(key):
    return key[4:] if key.startswith('vea-') else key


class PublicIds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = vea.graph()
        cls.catalog = vea.catalog()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.cli = ROOT / 'vea.py'

    def cli_run(self, *args, code=0, env=None):
        proc = subprocess.run([sys.executable, str(self.cli), *args], cwd=self.work,
                              capture_output=True, text=True, timeout=15,
                              env=env or dict(os.environ, HOME=str(self.work),
                                              USERPROFILE=str(self.work)))
        self.assertEqual(proc.returncode, code, proc.stderr)
        return proc.stdout

    def test_all_48_short_names_and_aliases(self):
        idx = engine.index(self.g)
        shorts = [short_name(k) for k in self.g]
        self.assertEqual(len(set(shorts)), 48)
        for key in self.g:
            row = self.g[key]
            short = short_name(key)
            self.assertEqual(idx[short], key)
            self.assertEqual(engine.resolve(self.g, short), key)
            self.assertEqual(engine.resolve(self.g, key), key)
            for word in [row['id'], *row['aliases']]:
                self.assertEqual(idx[word], key)
                self.assertEqual(engine.resolve(self.g, word), key)
            self.assertEqual(engine.lookup(self.g, short), [key])
        self.assertEqual(idx['memory'], 'memory')
        self.assertEqual(engine.resolve(self.g, 'vea-memory'), 'memory')
        self.assertEqual(engine.resolve(self.g, 'vea-core-memory'), 'memory')
        plan_short = engine.plan(self.g, skills=['video-caption'])
        plan_long = engine.plan(self.g, skills=['vea-video-caption'])
        self.assertEqual(plan_short, plan_long)
        # New opt-in modes and checked assets change the catalog hash. Pin the complete graph.
        self.assertEqual(engine.digest(self.g),
                         '246f2b848a3da240717d7c23150ee202c2d35338eae158d4c8956e4ced135ce9')

    def test_cli_table_all_47_public_short_ids(self):
        for key in sorted(set(self.g) - {'memory'}):
            short = short_name(key)
            with self.subTest(short=short):
                loaded = json.loads(self.cli_run('load', '--skill', short, '--json'))
                self.assertEqual(loaded['selected_ids'], [key])
                self.assertEqual(loaded['memory'], 'unused')
                self.assertEqual(loaded['skills'][0]['skill_id'], key)
                self.assertEqual(loaded['skills'][0]['content'],
                                 (ROOT / 'skills' / key / 'SKILL.md').read_text(encoding='utf8'))
                started = json.loads(self.cli_run(
                    'start', short, '--profile', 'core', '--json'))
                self.assertEqual(set(started['dependencies']), engine.closure(self.g, {key}))
                explained = json.loads(self.cli_run('search', '--explain', short))
                self.assertEqual(explained, [{'skill': key, 'exact': True}])
        caption = json.loads(self.cli_run(
            'start', 'video-caption', '--profile', 'core', '--json'))
        self.assertEqual(caption['dependencies'], {'vea-video-caption': []})
        self.assertEqual(caption['stages'], [['vea-video-caption']])

    def test_cli_short_long_unknown_and_phrases(self):
        self.assertEqual(json.loads(self.cli_run('info', 'video-caption')),
                         json.loads(self.cli_run('info', 'vea-video-caption')))
        self.assertEqual(json.loads(self.cli_run('check', 'video-caption'))['output'],
                         'caption track')
        out = json.loads(self.cli_run('run', '--skill', 'video-caption', '--json', 'Review PR'))
        self.assertEqual(out['selected_ids'], ['vea-video-caption'])
        self.assertEqual(out['skills'][0]['skill_id'], 'vea-video-caption')
        self.cli_run('load', '--skill', 'not-a-real-skill', code=2)
        self.cli_run('info', 'not-a-real-skill', code=2)
        with self.assertRaises(ValueError):
            engine.resolve(self.g, 'not-a-real-skill')
        phrase = json.loads(self.cli_run('search', '--explain', 'video caption'))
        self.assertTrue(all(not row.get('exact') for row in phrase))
        self.assertNotIn('exact', self.cli_run('search', '--explain', 'qwerty'))
        feedback = json.loads(self.cli_run(
            'feedback', '--skill', 'video-caption', '--result', 'helpful', '--source', 'human')
            or (self.work / '.vea' / 'feedback.jsonl').read_text().strip())
        self.assertEqual(feedback['skill'], 'vea-video-caption')
        self.cli_run('route', 'video-caption')
        self.cli_run('run', '--skill', 'code-frontend', '--json')

    def test_fictional_collisions_are_deterministic(self):
        graphs = [
            {'vea-x': {'id': 'vea-x', 'aliases': []},
             'x': {'id': 'vea-y', 'aliases': []}},
            {'vea-a': {'id': 'vea-a', 'aliases': ['vea-b']},
             'vea-b': {'id': 'vea-b', 'aliases': []}},
            {'vea-one': {'id': 'vea-one', 'aliases': ['vea-two']},
             'two': {'id': 'vea-two', 'aliases': []}},
        ]
        for graph in graphs:
            messages = []
            for candidate in (graph, dict(reversed(list(graph.items())))):
                with self.assertRaises(ValueError) as caught:
                    engine.index(candidate)
                messages.append(str(caught.exception))
            self.assertEqual(messages, ['Alias collision', 'Alias collision'])

    def test_memory_boundary_and_public_mcp(self):
        loader = lambda k: vea.read_verified(self.catalog[k])
        self.assertEqual(mcp.call('vea_load', {'skill': 'video-caption'},
                                  self.g, loader), loader('vea-video-caption'))
        self.assertEqual(mcp.call('vea_info', {'skill': 'video-caption'},
                                  self.g, loader), self.g['vea-video-caption'])
        for name, args in [
            ('vea_load', {'skill': 'memory'}),
            ('vea_load', {'skill': 'vea-memory'}),
            ('vea_load', {'skill': 'vea-core-memory'}),
            ('vea_load', {'skill': 'core-memory'}),
            ('vea_info', {'skill': 'memory'}),
            ('vea_plan', {'skills': ['memory']}),
        ]:
            with self.subTest(name=name, args=args), self.assertRaises(ValueError):
                mcp.call(name, args, self.g, loader)
        self.assertEqual(mcp.call('vea_list', {'query': 'memory'}, self.g, loader), {})
        self.assertNotIn('memory', mcp.call('vea_list', {}, self.g, loader))
        searched = mcp.call('search', {'query': 'memory'}, self.g, loader, True)
        self.assertNotIn('memory', searched['skills'])
        with self.assertRaises(ValueError):
            mcp.call('execute', {'skills': ['memory']}, self.g, loader, True)
        with self.assertRaises(ValueError):
            mcp.call('execute', {'skills': ['vea-memory']}, self.g, loader, True)
        for word in ['memory', 'vea-memory', 'vea-core-memory']:
            self.assertEqual(json.loads(self.cli_run('search', '--explain', word)), [])
            self.cli_run('load', '--skill', word, code=3)
        self.assertEqual(json.loads(self.cli_run('route', 'memory')),
                         {'selected_ids': [], 'memory': 'ask'})

    def test_catalog_graph_relationships_unchanged(self):
        self.assertEqual(len(self.g), 48)
        self.assertEqual({k for k in self.g if k != 'memory'},
                         {k for k in engine.index(self.g).values() if k != 'memory'})
        for key, row in self.g.items():
            for rel in ('requires', 'precedes', 'repairs', 'validates', 'enhances',
                        'shares', 'conflicts', 'replaces'):
                self.assertLessEqual(set(row.get(rel, [])), set(self.g))


if __name__ == '__main__':
    unittest.main()
