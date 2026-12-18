"""Regression tests for Memory denial, negation consistency and task guards."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import vea
import vea_engine as engine

ROOT = Path(__file__).resolve().parents[1]


class MemoryAndNegation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = vea.graph()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.cli = ROOT / 'vea.py'

    def cli_run(self, *args, code=0, script=None):
        proc = subprocess.run([sys.executable, str(script or self.cli), *args],
                              cwd=self.work, capture_output=True, text=True, timeout=15)
        self.assertEqual(proc.returncode, code, proc.stderr)
        return proc.stdout if code == 0 else proc.stderr

    def test_memory_denials_all_win_even_with_allow(self):
        cases = [
            "jangan gunakan memori", "do not use memory", "please do not read memory",
            "tanpa memori", "jangan akses memori", "never use memory",
            "jangan pakai memori saya", "jangan pernah gunakan memori",
            "never access my memory", "do not save this to memory", "hindari memori",
            "jangan simpan ke memori", "do not store this in memory", "avoid using memory",
            "jangan baca dan simpan ke memori", "jangan simpan dan gunakan memori",
            "do not read and write memory", "jangan baca, simpan, atau gunakan memori",
            "jangan simpan, dan gunakan memori", "do not use CSS and memory",
        ]
        for task in cases:
            with self.subTest(task=task):
                out = json.loads(self.cli_run(
                    'run', '--skill', 'memory', '--skill', 'code-review', task,
                    '--allow-memory', '--json'))
                self.assertEqual(out['selected_ids'], ['code-review'])
                self.assertEqual(out['memory'], 'denied')
                self.assertEqual([row['skill_id'] for row in out['skills']], ['code-review'])
                self.assertNotIn('# Memory', json.dumps(out))
                route = json.loads(self.cli_run('route', task, '--allow-memory'))
                self.assertEqual(route['memory'], 'denied')
                self.assertNotIn('memory', route['selected_ids'])

    def test_positive_clause_remains_when_memory_is_denied(self):
        out = json.loads(self.cli_run(
            'run', '--skill', 'memory', '--skill', 'code-review',
            'jangan gunakan memori, review kode', '--allow-memory', '--json'))
        self.assertEqual(out['memory'], 'denied')
        self.assertEqual(out['selected_ids'], ['code-review'])
        route = json.loads(self.cli_run(
            'route', 'jangan gunakan memori, review kode', '--allow-memory'))
        self.assertEqual(route, {'selected_ids': ['code-review'], 'memory': 'denied'})
        route = json.loads(self.cli_run(
            'route', 'jangan baca dan simpan ke memori, review kode', '--allow-memory'))
        self.assertEqual(route, {'selected_ids': ['code-review'], 'memory': 'denied'})

    def test_permission_states_aliases_and_unrelated_negation(self):
        ask = json.loads(self.cli_run(
            'run', '--skill', 'memory', '--skill', 'code-review',
            'Recall my last session', '--json'))
        self.assertEqual(ask['memory'], 'ask')
        self.assertEqual(ask['selected_ids'], ['code-review'])
        self.assertEqual([row['skill_id'] for row in ask['skills']], ['code-review'])
        allowed = json.loads(self.cli_run(
            'run', '--skill', 'memory', '--skill', 'code-review',
            'Recall my last session', '--allow-memory', '--json'))
        self.assertEqual(allowed['memory'], 'allowed')
        self.assertEqual(allowed['selected_ids'], ['memory', 'code-review'])
        self.assertIn('memory', [row['skill_id'] for row in allowed['skills']])
        denied = json.loads(self.cli_run(
            'run', '--skill', 'memory', '--skill', 'code-review',
            'Recall my last session', '--allow-memory', '--no-memory', '--json'))
        self.assertEqual(denied['memory'], 'denied')
        self.assertEqual(denied['selected_ids'], ['code-review'])
        self.cli_run('load', '--skill', 'memory', '--allow-memory', '--no-memory', code=3)
        self.cli_run('load', '--skill', 'vea-memory', '--allow-memory', '--no-memory', code=3)
        alias = json.loads(self.cli_run(
            'run', '--skill', 'vea-memory', '--skill', 'code-review',
            'jangan simpan ke memori', '--allow-memory', '--json'))
        self.assertEqual(alias['memory'], 'denied')
        self.assertEqual(alias['selected_ids'], ['code-review'])
        unrelated = json.loads(self.cli_run(
            'run', '--skill', 'memory', '--skill', 'code-review',
            'review kode tanpa CSS', '--json'))
        self.assertEqual(unrelated['memory'], 'ask')
        self.assertEqual(unrelated['selected_ids'], ['code-review'])
        self.assertEqual([row['skill_id'] for row in unrelated['skills']], ['code-review'])
        route = json.loads(self.cli_run('route', 'review kode tanpa CSS'))
        self.assertEqual(route, {'selected_ids': ['code-review'], 'memory': 'unused'})
        for text in ['Remember my preferences', 'Recall my last session', 'Ingat preferensiku']:
            self.assertEqual(json.loads(self.cli_run('route', text))['memory'], 'ask')
        self.assertEqual(json.loads(self.cli_run(
            'route', 'do not use CSS, recall my last session', '--allow-memory')),
            {'selected_ids': ['memory'], 'memory': 'allowed'})
        normalized = json.loads(self.cli_run(
            'run', '--skill', 'memory', '--skill', 'code-review',
            'DO   NOT\u00a0SAVE THIS TO MEMORY', '--allow-memory', '--json'))
        self.assertEqual((normalized['selected_ids'], normalized['memory']),
                         (['code-review'], 'denied'))
        curly = json.loads(self.cli_run(
            'route', 'don’t use my private memory', '--allow-memory', '--skill', 'memory'))
        self.assertEqual(curly, {'selected_ids': [], 'memory': 'denied'})

    def test_structured_memory_permission_and_positional_guard(self):
        plan = json.loads(self.cli_run('plan', '--skill', 'memory', '--allow-memory'))
        self.assertEqual(list(plan['dependencies']), ['memory'])
        started = json.loads(self.cli_run(
            'start', '--skill', 'memory', '--allow-memory', '--json'))
        self.assertEqual(list(started['dependencies']), ['memory'])
        self.cli_run('plan', '--skill', 'memory', code=2)
        self.cli_run('start', 'memory', '--allow-memory', '--json', code=2)
        self.cli_run('plan', 'memory', '--allow-memory', code=2)

    def test_silent_video_negation_and_fail_closed_others(self):
        for phrase in ['silent', 'tanpa suara', 'tanpa audio', 'no audio', 'without audio']:
            with self.subTest(phrase=phrase):
                out = json.loads(self.cli_run(
                    'plan', '--recipe', 'video', 'video ' + phrase, '--profile', 'full'))
                self.assertNotIn('vea-video-voice', out['dependencies'])
                self.assertNotIn('vea-audio-sfx', out['dependencies'])
                self.assertIn('vea-video-caption', out['dependencies'])
                start = json.loads(self.cli_run(
                    'start', 'video ' + phrase + ' dengan subtitle', '--profile', 'core', '--json'))
                self.assertNotIn('vea-video-voice', start['dependencies'])
                self.assertNotIn('vea-audio-sfx', start['dependencies'])
                self.assertIn('vea-video-caption', start['dependencies'])
        out = json.loads(self.cli_run(
            'start', 'Buat video tanpa suara dengan storytelling dan subtitle', '--json'))
        self.assertNotIn('vea-video-voice', out['dependencies'])
        self.assertNotIn('vea-audio-sfx', out['dependencies'])
        self.assertIn('vea-video-caption', out['dependencies'])
        state = self.work / 'never.json'
        for args in [
            ('plan', '--recipe', 'website', 'jangan SEO', '--profile', 'full', '--state', str(state)),
            ('plan', 'hindari website'),
            ('start', 'hindari website'),
            ('plan', '--recipe', 'website', 'tanpa suara'),
            ('adapt', 'hindari formulir', '--format', 'html'),
        ]:
            with self.subTest(args=args):
                err = self.cli_run(*args, code=2)
                self.assertTrue('--exclude' in err or '--skill' in err or 'flags' in err, err)
                self.assertFalse(state.exists())
        with self.assertRaises(ValueError):
            engine.suggest('hindari website')
        with self.assertRaises(ValueError):
            engine.suggest('website tanpa suara')
        self.assertEqual(engine.suggest('video tanpa suara'), 'video')

    def test_route_abstains_and_keeps_positive_clauses(self):
        self.assertEqual(json.loads(self.cli_run('route', 'do not perform a code review')),
                         {'selected_ids': [], 'memory': 'unused'})
        self.assertEqual(json.loads(self.cli_run(
            'route', 'do not perform a code review, debug failing test')),
            {'selected_ids': ['debugging'], 'memory': 'unused'})
        self.assertEqual(json.loads(self.cli_run('route', 'review kode tanpa CSS')),
                         {'selected_ids': ['code-review'], 'memory': 'unused'})
        positive = json.loads(self.cli_run('route', 'jangan SEO, buat website'))
        self.assertTrue(positive['selected_ids'])
        self.assertIn('code-review', positive['selected_ids'])

    def test_controls_renderer_budget_and_exclusions(self):
        out = json.loads(self.cli_run(
            'start', 'Buat website dengan SEO dan storytelling', '--profile', 'core', '--json'))
        self.assertIn('vea-growth-seo', out['dependencies'])
        self.assertIn('vea-write-storytelling', out['dependencies'])
        plan = json.loads(self.cli_run(
            'plan', 'Buat website dengan SEO dan storytelling', '--profile', 'core'))
        self.assertIn('vea-growth-seo', plan['dependencies'])
        self.assertIn('vea-write-storytelling', plan['dependencies'])
        for args in [
            ('plan', '--recipe', 'video', '--renderer', 'generate', 'pakai code'),
            ('start', '--recipe', 'video', '--renderer', 'generate', 'pakai code'),
            ('plan', '--recipe', 'video', '--renderer', 'code', 'generate video'),
            ('start', '--recipe', 'video', '--renderer', 'code', 'generate video'),
        ]:
            with self.subTest(args=args):
                self.cli_run(*args, code=2)
        excluded = json.loads(self.cli_run(
            'plan', '--recipe', 'website', '--exclude', 'growth-seo'))
        self.assertNotIn('vea-growth-seo', excluded['dependencies'])
        self.assertIn('vea-growth-seo', excluded['excluded'])
        err = self.cli_run(
            'plan', '--recipe', 'website', '--profile', 'core', '--skill', 'growth-seo',
            '--budget', '1', code=2)
        self.assertIn('Need at least', err)
        self.assertTrue(json.loads(self.cli_run(
            'adapt', 'buat formulir tanpa markdown', '--format', 'html'))['selected'])

    def test_plan_start_length_guard_and_input_hashes(self):
        for text in ['website ' + 'x' * 4100, 'x' * 4097, ' ' * 2 + 'y' * 4095,
                     '\ufb01' * 3000]:
            with self.subTest(length=len(text)):
                state = self.work / 'guarded.json'
                for cmd in ('plan', 'start'):
                    err = self.cli_run(cmd, text, '--state', str(state), code=2)
                    self.assertIn('4096', err)
                    self.assertFalse(state.exists())
        a = json.loads(self.cli_run(
            'start', 'video-caption', '--profile', 'core', '--json'))
        b = json.loads(self.cli_run(
            'start', '--skill', 'video-caption', '--profile', 'core', '--json'))
        self.assertEqual(a['dependencies'], b['dependencies'])
        self.assertNotEqual(a['plan_id'], b['plan_id'])
        c = json.loads(self.cli_run(
            'start', 'clear-writing', '--profile', 'core', '--json'))
        self.assertNotEqual(a['plan_id'], c['plan_id'])
        d = json.loads(self.cli_run('plan', 'website'))
        e = json.loads(self.cli_run('plan', '--recipe', 'website'))
        self.assertEqual(d['dependencies'], e['dependencies'])
        self.assertNotEqual(d['inputs_hash'], e['inputs_hash'])
        self.assertNotEqual(d['plan_id'], e['plan_id'])
        self.assertEqual(json.loads(self.cli_run('start', 'website', '--json')),
                         engine.plan(self.g, 'website'))

    def test_accessibility_cue(self):
        out = json.loads(self.cli_run(
            'start', 'Audit aksesibilitas dan cek performa web', '--profile', 'core', '--json'))
        self.assertIn('ui-audit', out['dependencies'])
        self.assertIn('vea-code-performance', out['dependencies'])
        self.assertEqual(
            engine.ranker.intents(self.g, 'audit aksesibilitas'), ['ui-audit'])

    def test_long_input_does_not_degrade_quadratically(self):
        big = ('jangan baca dan simpan ke memori, review kode ' * 700)[:32000]
        self.cli_run('route', big, '--allow-memory')
        long_plain = 'x ' * 1500
        self.cli_run('route', long_plain, code=0)
        self.cli_run('start', 'website ' + 'x' * 4100, code=2)


if __name__ == '__main__':
    unittest.main()
