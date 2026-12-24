"""Synthetic reference contract tests. No external applications are exercised."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from tools import open_ui

ROOT = Path(__file__).resolve().parents[1]
LOAD = ['load', '--skill', 'vea-design-ui', '--json']
REF = ['--ref', 'open-ui.md']


class OpenUI(unittest.TestCase):
    def setUp(self):
        self.row = open_ui.source()
        self.page = open_ui.PAGE.read_text(encoding='utf8')

    def run_cli(self, script, *args, code=0):
        proc = subprocess.run([sys.executable, str(script), *args],
                              capture_output=True, encoding='utf8')
        self.assertEqual(proc.returncode, code, proc.stderr)
        if code:
            self.assertEqual(proc.stdout, '')
            self.assertTrue(proc.stderr)
        return proc.stdout

    def test_exact_lookup_and_rights(self):
        helper = ROOT / 'tools/open_ui.py'
        self.assertEqual(self.run_cli(helper, '--check'), '5 pairs, 10 reviewed links\n')
        selected = self.run_cli(helper, 'selection')
        self.assertEqual(self.run_cli(helper, '1597364899'), selected)
        self.assertIn('1551272824', selected)
        self.assertEqual(selected.count('/DESIGN.md'), 2)
        for bad in ('SELECT', '159736489', '../input', '１５９７３６４８９９', 'shots-25'):
            self.run_cli(helper, bad, code=2)
        self.assertEqual(self.row['kind'], 'method_library')
        self.assertTrue(self.row['license'].startswith('Unverified'))
        self.assertNotIn(self.row['id'], (ROOT / 'registry/adaptations.json').read_text('utf8'))
        catalog = json.loads((ROOT / 'catalog.json').read_text('utf8'))
        self.assertEqual(len(catalog), 48)
        self.assertEqual([k for k, v in catalog.items() if 'open-ui.md' in v['references']],
                         ['vea-design-ui'])
        self.assertTrue(set(open_ui.CASES.values()) <= catalog.keys())

    def test_reject_wrong_owner_pin_label_path_duplicate_or_missing_guide(self):
        for bad in (self.page.replace('github.com/21ar/', 'github.com/other/', 1),
                    self.page.replace(self.row['revision'], 'main', 1),
                    self.page.replace('1597364899', '1597364898', 1),
                    self.page.replace('/DESIGN.md', '/../DESIGN.md', 1),
                    self.page.replace('1597364899', '1551272824'),
                    self.page.replace('vea-design-ui', 'ui-audit'),
                    '\n'.join(line for line in self.page.splitlines() if '| motion |' not in line)):
            with self.assertRaises(ValueError):
                open_ui.pairs(bad, self.row)
        with self.assertRaises(ValueError):
            open_ui.pairs(self.page, {**self.row, 'rights_status': 'permitted_adapt'})

    def test_index_checks_bytes_and_canonical_paths(self):
        files = self.row['audited_files']
        entries = {p.split('/')[2]: p for p in files if p.startswith('guides/references/')}
        for valid in (True, False):
            data = json.dumps({'entries': entries if valid else {}, 'legacy_entries': entries}).encode()
            self.row['audited_files']['guides/index.json'] = hashlib.sha256(data).hexdigest()
            with self.assertRaises(ValueError):
                open_ui.pairs(self.page, self.row, data + b' ')
            if valid:
                self.assertEqual(len(open_ui.pairs(self.page, self.row, data)), 15)
            else:
                with self.assertRaises(ValueError):
                    open_ui.pairs(self.page, self.row, data)

    def test_checkout_and_portable_load_only_on_request(self):
        with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(ROOT / 'vea.skill') as bundle:
            bundle.extractall(tmp)
            for cli in (ROOT / 'vea.py', Path(tmp) / 'vea/scripts/vea_cli.py'):
                def read(*args):
                    return json.loads(self.run_cli(cli, *LOAD, *args))['skills'][0]
                default = read()
                self.assertEqual(default['loaded_references'], [])
                self.assertNotIn('open-ui', default['content'])
                opt = read(*REF)
                self.assertEqual(opt['content'], default['content'])
                refs = opt['loaded_references']
                self.assertEqual([r['name'] for r in refs], ['open-ui.md'])
                self.assertEqual(refs[0]['content'], self.page)
                for case, outcome in [('touch clip', 'cannot_audit'), ('late result', 'steals focus'),
                                      ('reduced motion after', 'value resets')]:
                    self.assertTrue(any(case in line and outcome in line for line in self.page.splitlines()))
                self.run_cli(cli, 'load', '--skill', 'ui-audit', *REF, '--json', code=2)
