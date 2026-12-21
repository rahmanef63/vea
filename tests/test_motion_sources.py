"""The motion review must not silently repin other users of the same repo."""
import json
from pathlib import Path
import unittest
from datetime import date, datetime

ROOT = Path(__file__).resolve().parents[1]


class MotionReview(unittest.TestCase):
    def test_motion_review(self):
        def read(name):
            return json.loads((ROOT / 'registry' / name).read_text(encoding='utf8'))
        sources = {row['id']: row for row in read('sources.json')['sources']}
        motion = read('adaptations.json')['vea-video-motion']
        self.assertEqual(set(motion['pins']), set(motion['sources']))
        for key, row in motion['pins'].items():
            src = sources[key]
            self.assertEqual(src['rights_status'], 'permitted_adapt')
            self.assertRegex(row['revision'], r'^[a-f0-9]{40}$')
            self.assertEqual(row['license_evidence'], f"{src['canonical_url']}/blob/{row['revision']}/LICENSE")
            self.assertEqual(row['audited_files']['LICENSE'], src['audited_files']['LICENSE'])
            self.assertTrue(any(p.endswith(('/motion.md', '/animation.md')) for p in row['audited_files']))
            for digest in row['audited_files'].values():
                self.assertRegex(digest, r'^[a-f0-9]{64}$')
            self.assertLessEqual(datetime.fromisoformat(row['commit_date'].replace('Z', '+00:00')).date(),
                                 date.fromisoformat(row['reviewed_utc']))
            self.assertIn(row['revision'], (ROOT / 'NOTICE').read_text(encoding='utf8'))
