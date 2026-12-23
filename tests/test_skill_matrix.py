"""Cross-check the reviewed matrix against local evidence, without network access."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads((ROOT / path).read_bytes())


def line(ref):
    path, number = ref.split('#L')
    source = (ROOT / path).resolve(strict=True)
    if not source.is_relative_to(ROOT) or int(number) <= 0:
        raise ValueError('Invalid evidence path')
    return source.read_text(encoding='utf-8').splitlines()[int(number) - 1]


class AuditMatrix(unittest.TestCase):
    def test_sources_and_guide_evidence(self):
        audit = read('registry/skill-audit.json')
        src = {r['id']: r for r in read('registry/sources.json')['sources']}
        decisions = read('registry/adaptations.json')
        catalog = read('catalog.json')
        self.assertEqual(audit['skills'].keys(), decisions.keys())
        self.assertEqual(audit['skills'].keys(), catalog.keys())
        self.assertEqual(audit['sources'].keys(), src.keys())
        self.assertEqual(audit['prompt_samples'].keys(), read('registry/prompt-sources.json')['sources'].keys())
        self.assertEqual(set(audit['scale']), set('01234'))
        with ZipFile(ROOT / 'vea.skill') as archive:
            self.assertFalse(any(name.endswith(('skill-audit.json', 'skill-audit.md', 'sources.json'))
                                 and 'prompt-sources' not in name for name in archive.namelist()))
            for key, entry in audit['skills'].items():
                with self.subTest(skill=key):
                    decision = decisions[key]
                    pins = decision.get('pins', {})
                    self.assertEqual(entry['claim'], decision['practice'])
                    self.assertEqual(entry['upstream'], {
                        sid: pins.get(sid, {}).get('revision', src[sid]['review_revision'])
                        for sid in decision['sources']})
                    self.assertEqual(entry['guide'].split('#')[0], catalog[key]['path'])
                    self.assertIn(entry['anchor'], line(entry['guide']))
                    guide = archive.read('vea/assets/blobs/' + catalog[key]['sha256']).decode()
                    self.assertIn(entry['anchor'], guide)
                    self.assertIn('**Check the result.**', guide)
                    self.assertTrue(entry['mechanism'] and entry['gap'])
                    self.assertIn(entry['score'], {2, 3, 4})
                    if entry['score'] >= 3:
                        self.assertTrue(entry['tested_scope'] and line(entry['implementation']).strip())
                        self.assertIn('def test_', line(entry['test']))
                    else:
                        self.assertNotIn('tested_scope', entry)
                    if entry['score'] == 4:
                        self.assertTrue(line(entry['benchmark']))
        for sid, status in audit['sources'].items():
            with self.subTest(source=sid):
                row = src[sid]
                sha = row.get('review_revision', row['revision'])
                self.assertEqual(status['revision'], sha)
                self.assertEqual(status['rights'], row['rights_status'])
                self.assertEqual(status['license'], row['license'])
                if row['canonical_url'].startswith('https://github.com/'):
                    self.assertEqual(status['url'], row['canonical_url'] + '/tree/' + sha)
                overrides = [d['pins'][sid] for d in decisions.values() if sid in d.get('pins', {})]
                self.assertEqual(status['matched_digests'], len(row.get('audited_files', {}))
                                 + sum(len(pin['audited_files']) for pin in overrides))
                if any(sid in d['sources'] for d in decisions.values()):
                    self.assertEqual(status['use'], 'mapped')
                    self.assertIn(status['example_file'].split('#')[0], row['audited_files'])
                    self.assertTrue(status['method'])
                elif row['rights_status'].startswith('blocked_'):
                    self.assertEqual((status['use'], status['score']), ('blocked', 0))
                else:
                    use = 'unmapped' if row['rights_status'] == 'permitted_adapt' else 'reference'
                    self.assertEqual((status['use'], status['score']), (use, 1))

    def test_markdown_matches(self):
        subprocess.run([sys.executable, ROOT / 'tools/audit_matrix.py', '--check'], check=True)
