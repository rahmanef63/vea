"""Exercise the follow-up procedures with synthetic inputs and local guides only."""
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from itertools import product
import json
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import vea


def read(path):
    return json.loads((vea.ROOT / path).read_bytes())


class CandidateReview(unittest.TestCase):
    def command(self, *args, status=0):
        out = StringIO()
        with redirect_stdout(out):
            self.assertEqual(vea.main(list(args)), status)
        return json.loads(out.getvalue())

    def test_review_evidence(self):
        audit = read('registry/skill-audit.json')
        records = audit['candidate_review']
        self.assertEqual(len(records), 19)
        sources = {s['id']: s for s in read('registry/sources.json')['sources']}
        catalog = vea.catalog()
        for sid, record in records.items():
            with self.subTest(source=sid):
                src = sources[sid]
                self.assertEqual(src['rights_status'], 'permitted_adapt')
                row = audit['sources'][sid]
                if src['canonical_url'].startswith('https://github.com/'):
                    link = row.get('example_file') or record['file']
                    path, number = link.split('#L')
                    self.assertIn(path, src['audited_files'])
                    self.assertGreater(int(number), 0)
                targets = {k for k, r in audit['skills'].items() if sid in r['upstream']}
                if not targets:
                    self.assertEqual(row['use'], 'unmapped')
                    self.assertTrue(record['defer'].strip())
                    self.assertNotIn('applied_in', record)
                    continue
                self.assertNotIn('defer', record)
                self.assertEqual(targets, record['applied_in'].keys())
                for skill, ref in record['applied_in'].items():
                    path, number = ref.split('#L')
                    entry = catalog[skill]
                    candidates = [entry, *entry['references'].values()]
                    asset = next(item for item in candidates if item['path'] == path)
                    self.assertGreater(int(number), 0)
                    self.assertTrue(vea.read_verified(asset).splitlines()[int(number)-1].strip())

    def test_public_acceptance_checks(self):
        # These are guide delivery checks. No agent is being scored.
        cases = {
            'code-review': ('single-worker control', 'config key'),
            'debugging': ('skipped', 'same fixture'),
            'research-facts': ('denominator', 'unrelated claims'),
            'research-synthesis': ('one participant', 'order unresolved'),
            'ops-handoff': ('unverified', 'job ID'),
            'ops-sop': ('changed amount', 'stale preview'),
        }
        for skill, phrases in cases.items():
            with self.subTest(skill=skill):
                check = self.command('check', skill)['check']
                for phrase in phrases:
                    self.assertIn(phrase, check)

    def test_guide_access_rechecked(self):
        args = ['load', '--skill', 'memory', '--json']
        first = self.command(*args, '--allow-memory')['skills'][0]
        self.assertEqual(first['loaded_references'], [])
        with patch.object(vea, 'read_verified', side_effect=AssertionError('read after denial')):
            denied = self.command(*args, '--allow-memory', '--no-memory', status=3)
            self.assertEqual(denied, {'memory': 'denied', 'skills': [], 'selected_ids': []})
            with self.assertRaises(ValueError):
                vea.main([*args, '--allow-memory', '--no-memory', '--ref', 'privacy-and-isolation.md'])

    def reference(self, name):
        result = self.command('load', '--skill', 'memory', '--allow-memory', '--ref', name, '--json')
        ref, = result['skills'][0]['loaded_references']
        self.assertEqual(ref['name'], name)
        with ZipFile(BytesIO((vea.ROOT / 'vea.skill').read_bytes())) as archive:
            item = json.loads(archive.read('vea/assets/catalog.json'))['memory']['references'][name]
            self.assertEqual(archive.read('vea/assets/' + item['path']).decode(), ref['content'])
        return ref['content']

    def test_operation_table(self):
        # Read the actual shipped table as plain data. Each input must match exactly one row.
        guide = self.reference('privacy-and-isolation.md')
        header = '| Operation | Bound | Grant | Writable | Fits | Next |'
        table = guide.split(header + '\n')[1].split('\n\n')[0].splitlines()[1:]
        rules = [[s.strip() for s in line.strip('|').split('|')] for line in table]
        self.assertTrue(all(len(rule) == 6 for rule in rules))
        used = set()
        for op, bound, granted, writable, fits in product(('read', 'change'), *[(False, True)]*4):
            values = [op] + ['yes' if flag else 'no' for flag in (bound, granted, writable, fits)]
            matches = [i for i, rule in enumerate(rules)
                       if all(cell in ('*', val) for cell, val in zip(rule[:-1], values))]
            self.assertEqual(len(matches), 1, values)
            used.update(matches)
            if not (bound and granted) or (op == 'change' and not writable):
                expected = 'stop'
            elif op == 'read':
                expected = 'inspect' if fits else 'omit'
            else:
                expected = 'verify' if fits else 'revise'
            self.assertEqual(rules[matches[0]][-1], expected, values)
        self.assertEqual(used, set(range(len(rules))))

    def test_time_examples(self):
        guide = self.reference('conflict-and-forgetting.md')
        for trigger, outcome in (('promised to ship', 'Completion is unknown'),
                                 ('shift change', 'earlier shift at 11.59 and the new shift at 12.00'),
                                 ('preference expired', 'cannot verify erasure')):
            row, = [line for line in guide.splitlines() if line.startswith('|') and trigger in line]
            self.assertIn(outcome, row.split('|')[2])
