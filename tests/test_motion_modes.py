"""Offline authoring modes across the checkout, installed package and public MCP."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

import vea
import vea_engine as engine
import vea_mcp as mcp

ROOT = Path(__file__).resolve().parents[1]
BRIEF = '  guided: Jangan ganti "R17".\nTiga catatan, satu laporan · €5  '


class MotionModes(unittest.TestCase):
    def test_cli_and_portable(self):
        with tempfile.TemporaryDirectory() as tmp:
            with ZipFile(ROOT / 'vea.skill') as bundle:
                bundle.extractall(tmp)
            for cli in (ROOT / 'vea.py', Path(tmp) / 'vea/scripts/vea_cli.py'):
                for skill in ('video-motion', 'video-product'):
                    for mode in ('creative', 'guided'):
                        args = [sys.executable, cli, 'load', '--skill', skill, '--mode', mode,
                                '--brief', BRIEF, '--json']
                        reply = json.loads(subprocess.check_output(args, cwd=tmp, timeout=15))
                        self.assertEqual(reply['brief'], BRIEF)
                        self.assertEqual(reply['selected_ids'], ['vea-' + skill])
                        self.assertEqual((reply['mode'], reply['evidence']), (mode, 'plan_only'))
                        row, = reply['skills']
                        self.assertEqual(row['loaded_references'], [])
                        self.assertEqual(row['content'], self.read(skill, mode))

    @staticmethod
    def read(skill, mode=None):
        args = {'skill': skill}
        if mode is not None:
            args['mode'] = mode
        return mcp.call('vea_load', args, vea.graph(), lambda k: vea.read_verified(vea.catalog()[k]))

    def test_one_cue_or_one_card(self):
        for skill in ('video-motion', 'video-product'):
            original = self.read(skill)
            short = self.read(skill, 'creative')
            full = self.read(skill, 'guided')
            self.assertIn(short, original)
            self.assertIn(full, original)
            self.assertNotIn(short, full)
            self.assertLessEqual(len(short.split()), 22)
            self.assertNotIn('\n', short)
            self.assertEqual(full.count('\n1. '), 1)
            self.assertIn('**Check the result.**', full)
            self.assertEqual(self.read(skill, 'frontier'), short)
            self.assertEqual(self.read(skill, 'kreatif'), short)
            self.assertEqual(self.read(skill, 'terpandu'), full)

    def test_fail_closed(self):
        for args in (['--brief', BRIEF], ['--mode', 'creative', '--ref', 'product-demo.md'],
                     ['--mode', 'guided', '--skill', 'video-motion'], ['--mode', 'creative', '--brief', '  ']):
            p = subprocess.run([sys.executable, ROOT / 'vea.py', 'load', '--skill', 'video-product', *args],
                               capture_output=True, timeout=15)
            self.assertEqual((p.returncode, p.stdout), (2, b''))
        for key, mode in [('memory', 'creative'), ('video-edit', 'guided'), ('video-motion', 'auto')]:
            with self.assertRaises(ValueError):
                self.read(key, mode)
        with self.assertRaises(ValueError):
            engine.motion_guide('vea-video-product', 'creative', lambda _: 'broken guide')
        with self.assertRaises(ValueError):
            mcp.call('vea_load', dict(skill='video-motion', mode='creative', brief=BRIEF),
                     vea.graph(), lambda _: self.fail('MCP must reject the brief before loading'))
