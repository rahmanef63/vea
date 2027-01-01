"""Offline creative-mode contracts. A packaging pass cannot judge an audience reaction."""
from contextlib import redirect_stdout
from io import StringIO
import json
import re
import unittest
from zipfile import ZipFile

import vea
import vea_mcp


STORY = 'vea-write-storytelling'
HUMANIZE = 'vea-write-humanize'
REFERENCE = 'creative-storytelling.md'


def cli(*args):
    buf = StringIO()
    with redirect_stdout(buf):
        code = vea.main([*args, '--json'])
        if code:
            raise AssertionError((args, code, buf.getvalue()))
    return json.loads(buf.getvalue())


class CreativeStorytelling(unittest.TestCase):
    def test_explicit_modes_share_one_checked_copy(self):
        basic, = cli('load', '--skill', 'storytelling')['skills']
        self.assertEqual(basic['loaded_references'], [])
        self.assertEqual(cli('load', '--skill', 'copywriting'), cli('load', '--skill', 'write-copy'))
        manual, = cli('load', '--skill', STORY, '--ref', REFERENCE)['skills']
        reference, = manual['loaded_references']
        self.assertEqual(reference['name'], REFERENCE)
        with ZipFile(vea.ROOT / 'vea.skill') as bundle:
            index = json.loads(bundle.read('vea/assets/catalog.json'))
            asset = index[STORY]['references'][REFERENCE]
            self.assertEqual(bundle.read('vea/assets/' + asset['path']).decode(), reference['content'])
        for name in ('creative-storytelling', 'cerita-kreatif'):
            with self.subTest(name=name):
                self.assertEqual(cli('load', '--skill', name, '--ref', REFERENCE)['skills'], [manual])
                output = cli('run', '--skill', name, '--skill', 'antislop', 'Naskah pendek')
                self.assertEqual(output['selected_ids'], [STORY, HUMANIZE])
                self.assertEqual(output['skills'][0], manual)
                self.assertEqual(output['skills'][1]['loaded_references'], [])
                self.assertEqual(output['memory'], 'unused')
        self.assertEqual(cli('load', '--skill', 'anti-slop'), cli('load', '--skill', 'write-humanize'))
        ordinary = cli('run', '--skill', STORY, 'The draft mentions cerita-kreatif')
        self.assertEqual(ordinary['skills'], [basic])

    def test_prompt_keeps_delivery_contract(self):
        content = vea.read_verified(vea.catalog()[STORY]['references'][REFERENCE]).strip()
        base = cli('prompt', 'write-storytelling')
        self.assertNotIn(content, base['instructions'])
        for name in ('creative-storytelling', 'cerita-kreatif'):
            result = cli('prompt', name)
            self.assertEqual(result['instructions'].count(content), 1)
            self.assertNotEqual(result['input'], base['input'])
            raw = cli('prompt', name, '--format', 'srt')
            self.assertIn(content, raw['instructions'])
            self.assertTrue(raw['input'].endswith('One raw SRT file only.'))

    def test_bilingual_selection_and_exclusions(self):
        graph = vea.graph()
        examples = {
            STORY: ['running gag', 'story callback', 'callback dalam cerita', 'misdirection',
                    'rule of 3', 'rule of three', 'foreshadowing', 'comedic timing',
                    'aturan tiga dalam komedi', 'cerita lucu', 'setup dan payoff', 'comedy sketch'],
            HUMANIZE: ['antislop', 'anti-slop', 'anti AI slop', 'hilangkan kesan AI'],
            'vea-video-script': ['skrip komedi', 'naskah video dengan running gag',
                                 'skrip konten sosial media', 'naskah sosmed', 'skrip medsos',
                                 'social media script', 'skrip untuk TikTok', 'naskah reels'],
            'vea-video-voice': ['intonasi punchline'],
            'vea-video-edit': ['edit timing komedi'],
            'vea-write-copy': ['copywriting tanpa antislop', 'copy medsos', 'social media copy'],
        }
        for key, phrases in examples.items():
            for query in phrases:
                with self.subTest(query=query):
                    self.assertEqual(vea.engine.lookup(graph, query)[:1], [key])
                    items = vea_mcp.call('search', {'query': query}, graph, self.fail, compact=True)
                    self.assertEqual(list(items['skills'])[:1], [key])
        for query in ('JavaScript callback function', 'timing belt', 'tanpa storytelling, buat naskah video'):
            self.assertNotIn(STORY, vea.engine.lookup(graph, query))
        self.assertNotIn(HUMANIZE, vea.engine.lookup(graph, 'copywriting tanpa antislop'))
        self.assertNotIn(STORY, vea.engine.lookup(graph, 'running gag', 'data'))

    def test_example_intervals_are_contiguous_and_cover_the_brief(self):
        text = vea.read_verified(vea.catalog()[STORY]['references'][REFERENCE])
        intervals = [(int(a), int(b)) for a, b in re.findall(r'^\| (\d+)–(\d+) \|', text, re.M)]
        self.assertTrue(intervals)
        cursor = 0
        for start, end in intervals:
            self.assertEqual(start, cursor)
            self.assertLess(start, end)
            cursor = end
        self.assertEqual(cursor, 16)
