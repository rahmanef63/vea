"""Offline contracts for Reincarnation. These tests do not score visual quality."""
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import urlsplit
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'skills' / 'reincarnation'
STUDIES = SKILL / 'references' / 'award-studies.md'
MODES = ('reincarnation-prototype', 'reinkarnasi-prototipe')
REFERENCES = {'prototype-only.md', 'concept-exploration.md', 'award-studies.md'}
PUBLISHERS = {
    'www.cssdesignawards.com': ('CSS Design Awards', 'Website of the Day', '/sites/'),
    'www.awwwards.com': ('Awwwards', 'Site of the Day', '/sites/'),
    'winners.webbyawards.com': ('The Webby Awards', 'Webby Winner, Best Mobile User Experience (Mobile Features)', '/2025/'),
    'thefwa.com': ('The FWA', 'FWA winner, Website', '/w/'),
}


def read(name):
    return json.loads((ROOT / name).read_text(encoding='utf8'))


def cli(*args, entry=ROOT / 'vea.py', error=False):
    r = subprocess.run([sys.executable, str(entry), *args], capture_output=True,
                       encoding='utf8', timeout=15)
    if r.returncode != (2 if error else 0) or (r.stdout if error else r.stderr):
        raise AssertionError((args, r.returncode, r.stderr[:240]))
    return r.stderr if error else json.loads(r.stdout)


class Reincarnation(unittest.TestCase):
    def test_award_records_have_attribution_and_reference_only_rights(self):
        records = {row['canonical_url']: row for row in read('registry/sources.json')['sources']
                   if 'reincarnation' in row['fields'] and row['kind'] == 'method_article'}
        audit = read('registry/skill-audit.json')
        adapted = {sid for row in read('registry/adaptations.json').values() for sid in row['sources']}
        text = STUDIES.read_text(encoding='utf8')
        entries = re.findall(r'^### ([0-9-]+) · \[([^\]]+)\]\((https://[^)]+)\)\n\n(.+)$', text, re.M)
        self.assertEqual(len(entries), 11)
        self.assertEqual({int(day[:4]) for day, *_ in entries}, set(range(2017, 2027)))
        self.assertEqual(len(records), len(entries))
        self.assertEqual({url for _, _, url, _ in entries}, set(records))
        self.assertEqual({urlsplit(url).netloc for url in records}, set(PUBLISHERS))
        for when, title, url, credit in entries:
            with self.subTest(title=title):
                row = records[url]
                link = urlsplit(url)
                source, award, prefix = PUBLISHERS[link.netloc]
                self.assertTrue(link.path.startswith(prefix) and len(link.path) > len(prefix))
                self.assertFalse(link.query or link.fragment)
                self.assertEqual(row['author'], source)
                self.assertEqual(row['review_name'], when[:4] + ' · ' + title)
                self.assertEqual(row['revision'], when)
                observed = date.fromisoformat(row['access_date'])
                if link.netloc == 'winners.webbyawards.com':
                    self.assertEqual(when, '2025')
                else:
                    self.assertLessEqual(date.fromisoformat(when), observed)
                self.assertTrue(credit.startswith(f'{source} · {award} · '))
                self.assertIn(credit, row['notes'])
                self.assertEqual(row['rights_status'], 'permitted_reference_only')
                self.assertNotIn(row['id'], adapted)
                status = audit['sources'][row['id']]
                self.assertEqual((status['url'], status['use'], status['matched_digests']),
                                 (url, 'reference', 0))

    def test_docs_and_catalog_resolve_the_same_files(self):
        catalog = read('catalog.json')
        item = catalog['reincarnation']
        self.assertEqual(set(item['references']), REFERENCES)
        guide = (SKILL / 'SKILL.md').read_text(encoding='utf8')
        designer = (ROOT / 'agents/designer.md').read_text(encoding='utf8')
        for name, ref in item['references'].items():
            path = SKILL / 'references' / name
            self.assertEqual(ROOT / ref['path'], path)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), ref['sha256'])
            self.assertIn('](references/' + name + ')', guide)
            self.assertIn('/skills/reincarnation/references/' + name, designer)
        for doc in ('guide.md', 'resources.md'):
            text = (ROOT / 'docs' / doc).read_text(encoding='utf8')
            paths = re.findall(r'\]\((\.\./skills/reincarnation/[^)]+)\)', text)
            self.assertIn('../skills/reincarnation/references/award-studies.md', paths)
            for path in paths:
                self.assertTrue((ROOT / 'docs' / path).is_file())

    def test_positive_scope_and_negative_requests(self):
        for task in ('Reincarnation prototype-only HTML', 'Reinkarnasi prototipe HTML saja',
                     'Reincarnation: prototype-only self-contained HTML',
                     'Rombak tampilan website lama, mockup HTML saja',
                     'Revamp the website, standalone HTML only', 'Revamp website, mockup HTML only',
                     'Revamp the website, HTML prototype only', 'Revamp my existing website, prototype only'):
            with self.subTest(task=task):
                self.assertEqual(cli('route', task)['selected_ids'], ['reincarnation'])
                self.assertEqual(cli('start', task, '--json')['dependencies'], {'reincarnation': []})
        for task in ('HTML prototype only', 'buat mockup HTML saja', 'jangan rombak tampilan website',
                     'do not use Reincarnation prototype-only HTML', 'audit UI tanpa rombak website'):
            self.assertNotIn('reincarnation', cli('route', task)['selected_ids'])
        self.assertEqual(cli('route', 'Reincarnation prototype-only HTML and frontend')['selected_ids'],
                         ['reincarnation', 'vea-code-frontend'])
        self.assertEqual(cli('route', 'audit UI tanpa rombak website')['selected_ids'], ['ui-audit'])

    def test_mockup_qualifiers_do_not_start_a_site_build(self):
        for task, qualifier in (
                ('Rombak tampilan website lama, mockup HTML saja dan responsif', 'vea-quality-responsive'),
                ('Revamp the website, standalone HTML only and audit UI', 'ui-audit')):
            with self.subTest(task=task):
                self.assertEqual(set(cli('route', task)['selected_ids']), {'reincarnation', qualifier})
                plan = cli('start', task, '--json')
                self.assertEqual(plan['recipe'], 'custom')
                self.assertEqual(set(plan['dependencies']), {'reincarnation', qualifier})
        # A separate, explicit choice of recipe still takes priority.
        explicit = cli('start', 'Revamp the website, standalone HTML only', '--recipe', 'website', '--json')
        self.assertEqual(explicit['recipe'], 'website')
        self.assertIn('vea-code-frontend', explicit['dependencies'])
        self.assertEqual(cli('route', 'standalone HTML only')['selected_ids'], ['vea-code-frontend'])

    def test_checkout_and_archive_require_explicit_selection(self):
        with tempfile.TemporaryDirectory() as tmp, ZipFile(ROOT / 'vea.skill') as package:
            package.extractall(tmp)
            for entry in (ROOT / 'vea.py', Path(tmp) / 'vea/scripts/vea_cli.py'):
                def load(alias, *extra):
                    result = cli('load', '--skill', alias, *extra, '--json', entry=entry)
                    self.assertEqual(result['selected_ids'], ['reincarnation'])
                    self.assertEqual(result['memory'], 'unused')
                    return result['skills'][0]
                self.assertEqual(load('reincarnation')['loaded_references'], [])
                study = load('reinkarnasi', '--ref', 'award-studies.md')
                self.assertEqual([r['name'] for r in study['loaded_references']], ['award-studies.md'])
                for alias in MODES:
                    refs = load(alias, '--ref', 'award-studies.md')['loaded_references']
                    self.assertEqual(len(refs), len(REFERENCES))
                    self.assertEqual({r['name'] for r in refs}, REFERENCES)
                    for ref in refs:
                        self.assertEqual(ref['content'], (SKILL / 'references' / ref['name']).read_text('utf8'))
                self.assertIn('Unknown reference', cli('load', '--skill', 'ui-audit', '--ref',
                                                       'award-studies.md', entry=entry, error=True))
                prompt = cli('prompt', MODES[0], '--format', 'html', '--json', entry=entry)
                self.assertEqual(prompt, cli('prompt', MODES[1], '--json', entry=entry))
                self.assertIn('One raw HTML file only.', prompt['input'])
                self.assertIn(STUDIES.read_text('utf8').strip(), prompt['instructions'])
                self.assertIn('Leave application files', prompt['instructions'])
                self.assertIn('Only after explicit approval to implement', prompt['instructions'])
                self.assertIn('Return only raw HTML', prompt['instructions'])
                for fmt in ('json', 'srt'):
                    self.assertIn('requires HTML', cli('prompt', MODES[1], '--format', fmt,
                                                       entry=entry, error=True))

    def test_local_install_and_memory_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            installed = cli('install', 'reincarnation', '--to', tmp)
            self.assertEqual(installed['installed'], ['reincarnation'])
            for name in REFERENCES:
                ref = Path('references') / name
                self.assertEqual((Path(tmp) / 'reincarnation' / ref).read_bytes(), (SKILL / ref).read_bytes())
        run = cli('run', '--skill', MODES[1], 'mockup HTML saja', '--json')
        self.assertEqual(run['memory'], 'unused')
        self.assertEqual({r['name'] for r in run['skills'][0]['loaded_references']}, REFERENCES)
        denied = cli('run', '--skill', MODES[0], '--skill', 'memory', '--no-memory', '--json')
        self.assertEqual(denied['selected_ids'], ['reincarnation'])
        self.assertEqual(denied['memory'], 'denied')
