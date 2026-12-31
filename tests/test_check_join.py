from itertools import product
from pathlib import Path
import json
import subprocess
import sys
import unittest
from tools.check_join import check


def payments(*keys):
    return [{'key': k, 'minor': 100} for k in keys]


class CheckJoin(unittest.TestCase):
    def cli(self, body, code):
        cmd = Path(__file__).resolve().parents[1] / 'tools/check_join.py'
        r = subprocess.run([sys.executable, str(cmd)], input=body, capture_output=True)
        self.assertEqual(r.returncode, code)
        self.assertEqual(bool(r.stderr), code == 2)
        self.assertNotIn(b'SAMPLE_KEY', r.stderr + r.stdout)
        return json.loads(r.stdout) if code != 2 else self.assertFalse(r.stdout)

    def test_compensating_losses(self):
        # An inner join can double one payment, drop another and still reconcile.
        case = dict(lookup=['SAMPLE_KEY', 'SAMPLE_KEY'], payments=payments('SAMPLE_KEY', 'B'))
        got = self.cli(json.dumps(case).encode(), 1)
        self.assertEqual(got, dict(passed=False, invalid_lookup_rows=[1, 2],
                                   multiplied_payments=[1], unmatched_payments=[2],
                                   before_rows=2, inner_rows=2, before_minor='200', inner_minor='200'))

    def test_clean_repeat_and_refund(self):
        case = dict(lookup=['A'], payments=payments('A', 'A', 'A'))
        case['payments'][1]['minor'] = -5
        case['payments'][2]['minor'] = 0
        self.assertEqual(self.cli(json.dumps(case).encode(), 0)['inner_minor'], '95')

    def test_invalid_contract(self):
        for raw in (b'{}', b'x' * 1_048_577, b'{"lookup":["A"],"lookup":["A"],"payments":[{"key":"A","minor":0}]}',
                    b'{"lookup":["A"],"payments":[{"key":"A","minor":true}]}',
                    b'{"lookup":["A"],"payments":[{"key":"A","minor":0.1}]}',
                    b'{"lookup":[" A"],"payments":[{"key":"A","minor":0}]}'):
            self.cli(raw, 2)

    def test_small_oracle(self):
        # Independent nested-loop inner join. Null never equals null.
        for a, b, x, y, m, n in product(('A', 'B', 'C', 'D', None), repeat=6):
            left = payments(a, b)
            right = [x, y, m, n]
            left[1]['minor'] = -20
            joined = [(i, row['minor']) for i, row in enumerate(left, 1)
                      for k in right if k is not None and k == row['key']]
            got = check(dict(lookup=right, payments=left))
            self.assertEqual((got['inner_rows'], got['inner_minor']), (len(joined), str(sum(v for _, v in joined))))
            self.assertEqual(got['invalid_lookup_rows'], [i for i, k in enumerate(right, 1)
                                                          if k is None or right.count(k) != 1])
            copies = [i for i, _ in joined]
            self.assertEqual(got['unmatched_payments'], [i for i in (1, 2) if i not in copies])
            self.assertEqual(got['multiplied_payments'], [i for i in (1, 2) if copies.count(i) > 1])
            self.assertEqual(got['passed'], None not in right and len(set(right)) == len(right) and copies == [1, 2])
