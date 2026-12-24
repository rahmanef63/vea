"""Run the documented plan through the checkout and the shipped archive."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

import vea
from vea_validate import check_bytes

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = (ROOT / 'skills/vea-video-product/references/video-plan.md').read_text(encoding='utf-8')
RAW = EXAMPLE.split('~~~json\n')[1].split('~~~')[0].encode()


def invoke(script, *args, data=None, status=0):
    p = subprocess.run([*script, *args], input=data, capture_output=True, timeout=10)
    if p.returncode != status or (p.stdout if status else p.stderr):
        raise AssertionError((args, p.returncode, p.stdout[:200], p.stderr[:200]))
    return json.loads(p.stderr if status else p.stdout)


class VideoPlan(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(RAW)

    def check(self, plan):
        return check_bytes(json.dumps(plan).encode(), 'video-plan')

    def test_frame_boundaries_and_pacing(self):
        self.plan['changes'] = [90]
        self.assertEqual(self.check(self.plan)['longest_hold_frames'], 90)
        self.plan['changes'] = [89]
        with self.assertRaisesRegex(ValueError, 'three seconds'):
            self.check(self.plan)
        self.plan['pace'] = 'standard'
        self.assertEqual(self.check(self.plan)['longest_hold_frames'], 91)
        self.plan['pace'] = 'fast-demo'
        # A cut at 90 is not evidence of a visual change.
        self.plan['changes'] = []
        with self.assertRaisesRegex(ValueError, 'three seconds'):
            self.check(self.plan)

    def test_sparse_sampling_counterexamples(self):
        # Recreate the default schedule on a 32 s synthetic timeline. This tests
        # metadata and sampling blind spots, without running a renderer.
        samples = [54 + 120 * i for i in range(8)]
        stills = [samples[i] for i in (1, 4, 7)]
        self.assertTrue(all(t not in range(179, 181) for t in samples))
        self.assertTrue(all(t not in range(183, 279) for t in stills))
        plan = self.plan
        plan.update(frames=960, scenes=[{'start': 0, 'end': 960}],
                    changes=[90, 180, 183, 279, *range(360, 960, 90)])
        with self.assertRaisesRegex(ValueError, 'three seconds'):
            self.check(plan)
        plan['changes'].insert(3, 231)
        boxes = plan['layouts']['9:16']['boxes']
        boxes.append([179, 181, 200, 710, 850, 831])
        with self.assertRaisesRegex(ValueError, '9:16 box 4'):
            self.check(plan)
        boxes[-1][-1] = 820
        self.check(plan)
        # Decorative overlap stays outside the protected label list. An actual
        # foreground occlusion can only be assessed on the rendered frames.
        boxes.append([179, 181, 300, 750, 800, 810])
        with self.assertRaisesRegex(ValueError, 'overlaps box 4'):
            self.check(plan)

    def test_projected_rectangles(self):
        rects = self.plan['layouts']['9:16']['boxes']
        rects[1][3] = 580
        self.check(self.plan)
        rects[1][3] -= 1
        with self.assertRaisesRegex(ValueError, '9:16 box 2 overlaps box 1 at frame 10'):
            self.check(self.plan)
        rects[1][3] = 610
        rects[1][-1] = 831
        with self.assertRaisesRegex(ValueError, '9:16 box 2'):
            self.check(self.plan)
        rects[1][-1] = 830
        rects[2][0] = 72
        self.check(self.plan)
        rects[2][0] = 71
        with self.assertRaisesRegex(ValueError, 'overlaps'):
            self.check(self.plan)

    def test_invalid_fields(self):
        for key, value in (
            ('frames', True), ('fps', 0), ('fps', 29.97), ('pace', 'typo'),
            ('changes', [90, 90]), ('changes', [0, 90]), ('changes', [90, 180]),
            ('voice', [[2, 8], [7, 12]]), ('captions', [[45, 181]]), ('sfx', [180]),
            ('scenes', [{'start': 0, 'end': 179}]),
            ('scenes', [{'start': 0, 'end': 180, 'interaction': [0, 3, 2, 12]}]),
            ('layouts', {}), ('layouts', {'4:3': {}}), ('extra', 'not supported'),
            ('layouts', {'16:9': {'safe': [0, 0, 1, 1], 'boxes': [[]] * 513}}),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.check({**self.plan, key: value})
        for start in (89, 91):
            self.plan['scenes'][1]['start'] = start
            with self.assertRaisesRegex(ValueError, 'scene 2'):
                self.check(self.plan)

    def test_plan_cli_and_portable_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            with ZipFile(ROOT / 'vea.skill') as archive:
                archive.extractall(tmp)
            for cmd in ([sys.executable, ROOT / 'vea.py'],
                        [sys.executable, Path(tmp) / 'vea/scripts/vea_cli.py']):
                load = ['load', '--skill', 'video-product', '--json']
                self.assertFalse(invoke(cmd, *load)['skills'][0]['loaded_references'])
                refs = invoke(cmd, *load, '--ref', 'video-plan.md')['skills'][0]['loaded_references']
                self.assertEqual([r['content'] for r in refs], [EXAMPLE])
                args = ['validate', '-', '--format', 'video-plan']
                receipt = invoke(cmd, *args, data=RAW)
                self.assertEqual(receipt, self.check(self.plan) | {'sha256': hashlib.sha256(RAW).hexdigest()})
                self.assertEqual(receipt['scope'], 'video-plan')
                self.assertEqual(receipt['boxes'], {'16:9': 3, '9:16': 3})
                self.assertEqual([receipt[k] for k in ('voice', 'captions', 'sfx')], [2, 2, 1])
                for bad in (b'{"private-note":1,"private-note":2}', b'{"private-note":"do not echo"}'):
                    error = invoke(cmd, *args, data=bad, status=2)
                    self.assertFalse(error['passed'])
                    self.assertNotIn('private-note', error['error'])


class VideoDiscovery(unittest.TestCase):
    def test_media_queries(self):
        graph = vea.graph()
        for query, expected in json.loads((ROOT / 'tests/media_queries.json').read_text()):
            with self.subTest(query=query):
                hits = vea.engine.lookup(graph, query)
                selected = vea.select(query, [], False, False)
                want = [expected] if expected else []
                self.assertEqual(hits[:1], want)
                self.assertEqual(selected, {'selected_ids': want, 'memory': 'unused'})

    def test_nonvideo_explainers(self):
        for text in ('write a product explainer article', 'buat artikel penjelasan produk',
                     'create a CLI explainer document', 'build a landing page for a product explainer'):
            ids = vea.select(text, [], False, False)['selected_ids']
            self.assertNotIn('vea-video-product', ids)
        self.assertIn('vea-code-frontend', ids)
        for text in ('edit my article not a product demo video', 'sunting artikel bukan video demo produk'):
            self.assertEqual(vea.select(text, [], False, False)['selected_ids'], ['clear-writing'])
        self.assertNotIn('vea-video-caption',
                         vea.select('translate photo captions on the checkout page', [], False, False)['selected_ids'])
        self.assertEqual(vea.select('translate the voiceover and captions for a demo video',
                                   [], False, False)['selected_ids'],
                         ['vea-video-voice', 'vea-video-caption'])

    def test_explainer_renderer(self):
        for args, target in (
            (['explainer video', '--renderer', 'code'], 'vea-code-animation'),
            (['build an explainer video using code'], 'vea-code-animation'),
            (['buat video penjelasan pakai kode'], 'vea-code-animation'),
            (['buat video penjelasan dengan kode'], 'vea-code-animation'),
            (['generate video explainer'], 'vea-video-generate'),
            (['produce an explainer video using FFmpeg'], 'vea-video-ffmpeg'),
        ):
            plan = invoke([sys.executable, ROOT / 'vea.py'], 'plan', *args)
            self.assertIn(target, plan['dependencies'])
            self.assertIn('vea-video-storyboard', plan['dependencies'])
            self.assertNotIn('vea-video-product', plan['dependencies'])

    def test_public_entry_points(self):
        script = [sys.executable, ROOT / 'vea.py']
        for text, target in (
            ('terjemahkan subtitle video produk', 'vea-video-caption'),
            ('audit UI video produk', 'ui-audit'),
            ('explainer video.', 'vea-video-storyboard'),
            ('video demo product', 'vea-video-product'),
        ):
            rows = invoke(script, 'search', text, '--explain')
            self.assertEqual(rows[0]['skill'], target)
            self.assertEqual(invoke(script, 'route', text)['selected_ids'], [target])
            plan = invoke(script, 'plan', text)
            self.assertIn(target, plan['dependencies'])
            self.assertEqual('vea-video-product' in plan['dependencies'], target == 'vea-video-product')
        self.assertIn('ui-audit', invoke(script, 'plan', 'review UI')['dependencies'])
        self.assertIn('vea-video-product', invoke(script, 'plan', 'product explainer video using code')['dependencies'])
        self.assertEqual(invoke(script, 'route', 'translate the video')['selected_ids'], [])
        self.assertEqual(invoke(script, 'route', 'translate the video', '--skill', 'video-voice')
                         ['selected_ids'], ['vea-video-voice'])
        self.assertEqual(invoke(script, 'route', 'jangan buat video demo produk')['selected_ids'], [])
        for text in ('translate the product demo video', 'product presentation'):
            p = subprocess.run([*script, 'start', text, '--json'], capture_output=True, timeout=10)
            self.assertEqual((p.returncode, p.stdout), (2, b''))
            self.assertIn(b'No clear workflow', p.stderr)


class ProductDemoRecipe(unittest.TestCase):
    def test_opt_in_recipe_and_packaged_fixture(self):
        path = ROOT / 'skills/vea-video-product/references/product-demo.md'
        recipe = path.read_text(encoding='utf-8')
        raw = recipe.split('~~~json\n')[1].split('~~~')[0].encode()
        plan = json.loads(raw)
        self.assertEqual(len([s for s in plan['scenes'] if 'interaction' in s]), 2)
        self.assertEqual(set(plan['sfx']), {s['interaction'][2] for s in plan['scenes'] if 'interaction' in s})
        expected = check_bytes(raw, 'video-plan')
        self.assertEqual((expected['fps'], expected['frames'], expected['scenes']), (30, 900, 6))
        self.assertLessEqual(expected['longest_hold_frames'], 90)
        self.assertEqual(expected['boxes'], {'9:16': 8})
        with tempfile.TemporaryDirectory() as tmp:
            with ZipFile(ROOT / 'vea.skill') as archive:
                archive.extractall(tmp)
            for cmd in ([sys.executable, ROOT / 'vea.py'],
                        [sys.executable, Path(tmp) / 'vea/scripts/vea_cli.py']):
                load = ['load', '--skill', 'video-product', '--json']
                self.assertFalse(invoke(cmd, *load)['skills'][0]['loaded_references'])
                refs = invoke(cmd, *load, '--ref', 'product-demo.md')['skills'][0]['loaded_references']
                self.assertEqual([r['content'] for r in refs], [recipe])
                self.assertEqual(invoke(cmd, 'validate', '-', '--format', 'video-plan', data=raw),
                                 expected | {'sha256': hashlib.sha256(raw).hexdigest()})
