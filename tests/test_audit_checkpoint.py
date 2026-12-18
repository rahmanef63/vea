"""Regression tests for checkpoint shape and invariant validation."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import vea
import vea_engine as engine
import vea_session as session

ROOT = Path(__file__).resolve().parents[1]


class Checkpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = vea.graph()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.cli = ROOT / 'vea.py'
        self.artifact = self.work / 'artifact.txt'
        self.artifact.write_bytes(b'checked output')

    def cli_run(self, *args, code=0):
        proc = subprocess.run([sys.executable, str(self.cli), *args], cwd=self.work,
                              capture_output=True, text=True, timeout=15)
        self.assertEqual(proc.returncode, code, proc.stderr)
        return proc.stdout

    def write(self, name, value):
        path = self.work / name
        path.write_text(json.dumps(value, sort_keys=True, indent=2) + '\n')
        return path

    def review_state(self, name='job.json'):
        state = self.work / name
        state.unlink(missing_ok=True)
        self.cli_run('plan', '--recipe', 'review', '--input-id', 'demo', '--state', str(state))
        return state

    def valid_done(self, state, step='code-review', artifact=None):
        row = self.artifact if artifact is None else artifact
        digest = hashlib.sha256(Path(row).read_bytes()).hexdigest()
        item = {'key': session.key(state, step), 'output': digest}
        return item

    def assert_rejected(self, state, name='bad.json'):
        path = self.work / name
        if isinstance(state, Path):
            path = state
            original = path.read_bytes()
        else:
            path.write_text(json.dumps(state, sort_keys=True, indent=2) + '\n')
            original = path.read_bytes()
        for command in [('resume',), ('next',)]:
            proc = subprocess.run([sys.executable, str(self.cli), *command,
                                   '--state', str(path)], cwd=self.work,
                                  capture_output=True, text=True, timeout=15)
            self.assertEqual(proc.returncode, 2, proc.stderr)
            self.assertEqual(proc.stdout, '')
            self.assertNotIn('Traceback', proc.stderr)
            self.assertEqual(path.read_bytes(), original)
        with self.assertRaises(ValueError):
            session.read(path, self.g)
        try:
            raw = json.loads(path.read_text())
        except ValueError:
            return
        with self.assertRaises(ValueError):
            session.status(raw)

    def test_finish_rejects_empty_done_without_rewrite(self):
        state = self.review_state()
        data = json.loads(state.read_text())
        data['done']['code-review'] = {}
        state.write_text(json.dumps(data, sort_keys=True, indent=2) + '\n')
        before = state.read_bytes()
        proc = subprocess.run([sys.executable, str(self.cli), 'finish', '--state', str(state)],
                              cwd=self.work, capture_output=True, text=True, timeout=15)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertNotIn('Traceback', proc.stderr)
        self.assertEqual(state.read_bytes(), before)

    def test_invalid_json_and_shapes(self):
        for name, payload in [
            ('list.json', '[]'), ('string.json', '"text"'), ('null.json', 'null'),
            ('number.json', '3'), ('broken.json', '{bad'),
        ]:
            path = self.work / name
            path.write_text(payload)
            self.assert_rejected(path)
        valid = json.loads(self.review_state().read_text())
        variants = []
        for field in ['plan', 'done', 'attempts', 'repairs', 'failure', 'finished']:
            row = copy.deepcopy(valid)
            row.pop(field)
            variants.append(('missing-' + field, row))
        cases = {
            'done-list': dict(valid, done=[]),
            'attempts-list': dict(valid, attempts=[]),
            'repairs-string': dict(valid, repairs='0'),
            'repairs-negative': dict(valid, repairs=-1),
            'repairs-over': dict(valid, repairs=4),
            'finished-string': dict(valid, finished='yes'),
            'unknown-state-field': dict(valid, extra=True),
            'unknown-step': dict(valid, done={'other': {'key': '0' * 64, 'output': '1' * 64}}),
            'done-not-object': dict(valid, done={'code-review': 'x'}),
            'done-missing-key': dict(valid, done={'code-review': {'output': '1' * 64}}),
            'done-bad-key': dict(valid, done={'code-review': {'key': 'xyz', 'output': '1' * 64}}),
            'done-bad-output': dict(valid, done={'code-review': {'key': '0' * 64, 'output': '1' * 5}}),
            'done-wrong-key': dict(valid, done={'code-review': {'key': '0' * 64, 'output': '1' * 64}}),
            'done-extra-field': dict(valid, done={'code-review': self.valid_done(valid) | {'extra': 1}}),
            'done-validation-nondelivery': dict(
                valid, done={'code-review': self.valid_done(valid) | {'validation': {'passed': True}}}),
            'attempts-unknown': dict(valid, attempts={'other': 1}),
            'attempts-type': dict(valid, attempts={'code-review': '1'}),
            'attempts-bool': dict(valid, attempts={'code-review': True}),
            'attempts-negative': dict(valid, attempts={'code-review': -1}),
            'attempts-over': dict(valid, attempts={'code-review': 3}),
            'failure-type': dict(valid, failure='x'),
            'failure-missing': dict(valid, failure={'step': 'code-review'}),
            'failure-score-high': dict(valid, failure={'step': 'code-review', 'score': 101, 'previous': None}),
            'failure-score-bool': dict(valid, failure={'step': 'code-review', 'score': True, 'previous': None}),
            'failure-previous-high': dict(valid, failure={'step': 'code-review', 'score': 50, 'previous': 101}),
            'failure-step-unknown': dict(valid, failure={'step': 'other', 'score': 50, 'previous': None}),
            'scores-list': dict(valid, scores=[]),
            'scores-unknown': dict(valid, scores={'other': 50}),
            'scores-low': dict(valid, scores={'code-review': -1}),
            'scores-high': dict(valid, scores={'code-review': 101}),
            'scores-bool': dict(valid, scores={'code-review': True}),
            'scores-mismatch': dict(
                valid, failure={'step': 'code-review', 'score': 80, 'previous': None},
                scores={'code-review': 90}),
            'finished-incomplete': dict(valid, finished=True),
            'finished-with-failure': dict(
                valid, finished=True, done={'code-review': self.valid_done(valid)},
                failure={'step': 'code-review', 'score': 50, 'previous': None}),
            'done-and-failed-step': dict(
                valid, done={'code-review': self.valid_done(valid)},
                failure={'step': 'code-review', 'score': 50, 'previous': None},
                scores={'code-review': 50}),
        }
        for name, row in variants + list(cases.items()):
            with self.subTest(case=name):
                self.assert_rejected(row, name + '.json')

    def test_empty_output_hash_and_closure_rejected(self):
        valid = json.loads(self.review_state().read_text())
        p = valid['plan']
        empty = hashlib.sha256(b'').hexdigest()
        key = engine.digest([p['version'], p['graph'], p['model_hash'], p['inputs_hash'],
                             p['recipe'], p['excluded'], p['profile'], 'code-review', []])
        state = dict(valid, done={'code-review': {'key': key, 'output': empty}})
        self.assert_rejected(state, 'empty-output.json')
        video = engine.plan(self.g, 'video')
        state = session.init(video)
        step = 'vea-video-audit'
        state['done'][step] = {'key': '0' * 64, 'output': '1' * 64}
        self.assert_rejected(state, 'closure.json')

    def test_valid_v33_checkpoint_finish_and_reuse(self):
        state = self.review_state()
        raw = json.loads(state.read_text())
        self.assertNotIn('scores', raw)
        self.assertEqual(session.status(raw)['status'], 'ready')
        self.cli_run('verify', 'code-review', '--artifact', str(self.artifact), '--state', str(state))
        verified = json.loads(state.read_text())
        self.assertEqual(session.status(verified)['status'], 'verified')
        self.assertEqual(session.read(state, self.g), verified)
        self.cli_run('finish', '--state', str(state))
        finished = session.read(state, self.g)
        self.assertEqual(session.status(finished)['status'], 'finished')
        reused = self.work / 'reused.json'
        out = json.loads(self.cli_run(
            'plan', '--recipe', 'review', '--input-id', 'demo', '--state', str(reused),
            '--reuse', str(state)))
        self.assertEqual(out['reused'], ['code-review'])
        read_back = session.read(reused, self.g)
        self.assertEqual(session.status(read_back)['status'], 'verified')
        self.assertEqual(read_back['done']['code-review'], finished['done']['code-review'])
        fake = copy.deepcopy(finished)
        fake['done']['code-review'] = {}
        fake_path = self.write('fake.json', fake)
        fresh = self.work / 'fresh.json'
        self.cli_run('plan', '--recipe', 'review', '--input-id', 'demo',
                     '--state', str(fresh), '--reuse', str(fake_path), code=2)
        self.assertFalse(fresh.exists())
        with self.assertRaises(ValueError):
            session.reuse(session.init(engine.plan(self.g, 'review')), fake)
        not_finished = copy.deepcopy(finished)
        not_finished['finished'] = False
        old_unfinished = self.write('unfinished.json', not_finished)
        self.assertEqual(session.status(session.read(old_unfinished, self.g))['status'], 'verified')
        fresh2 = self.work / 'fresh2.json'
        self.cli_run('plan', '--recipe', 'review', '--input-id', 'demo',
                     '--state', str(fresh2), '--reuse', str(old_unfinished), code=2)
        self.assertFalse(fresh2.exists())
        with self.assertRaises(ValueError):
            session.reuse(session.init(engine.plan(self.g, 'review')), not_finished)

    def test_verify_failure_repair_and_verify_error_leave_state(self):
        state = self.review_state()
        self.cli_run('verify', 'code-review', '--fail', '--score', '65', '--state', str(state))
        failed = session.read(state, self.g)
        self.assertEqual(session.status(failed)['status'], 'repair')
        self.assertEqual(failed['failure'], {'step': 'code-review', 'score': 65, 'previous': None})
        self.assertEqual(failed['scores'], {'code-review': 65})
        self.cli_run('repair', '--state', str(state))
        repaired = session.read(state, self.g)
        self.assertEqual(session.status(repaired)['status'], 'ready')
        self.assertEqual((repaired['repairs'], repaired['attempts']),
                         (1, {'code-review': 1}))
        before = state.read_bytes()
        empty = self.work / 'empty.txt'
        empty.write_bytes(b'')
        err = self.cli_run('verify', 'code-review', '--artifact', str(empty),
                           '--state', str(state), code=2)
        self.assertNotIn('Traceback', err)
        self.assertEqual(state.read_bytes(), before)

    def test_partial_parallel_stage_checkpoint(self):
        plan = engine.plan(self.g, 'website')
        index = next(i for i, group in enumerate(plan['stages']) if len(group) > 1)
        state = session.init(plan)
        for group in plan['stages'][:index]:
            for step in group:
                session.verify(state, step, self.artifact, False, None)
        done_step = plan['stages'][index][0]
        session.verify(state, done_step, self.artifact, False, None)
        path = self.work / 'partial.json'
        session.save(path, state, True)
        loaded = session.read(path, self.g)
        status = session.status(loaded)
        self.assertEqual(status['status'], 'ready')
        self.assertEqual(status['completed'],
                         sorted([k for group in plan['stages'][:index] for k in group] + [done_step]))
        self.assertEqual(status['next'], plan['stages'][index][1:])
        out = json.loads(self.cli_run('next', '--state', str(path), '--load'))
        self.assertEqual(out['next'], plan['stages'][index][1:])

    def test_delivery_receipt_validation(self):
        state = self.work / 'delivery.json'
        self.cli_run('adapt', 'conversion funnel', '--format', 'json', '--state', str(state))
        data = json.loads(state.read_text())
        contract = data['plan']['delivery']
        self.assertEqual(contract['step'], 'vea-data-funnel')
        good = self.work / 'out.json'
        good.write_bytes(b'{"converted": 0}')
        self.cli_run('verify', 'vea-data-funnel', '--artifact', str(good), '--state', str(state))
        valid = json.loads(state.read_text())
        receipt = valid['done']['vea-data-funnel']['validation']
        self.assertEqual((receipt['passed'], receipt['scope'], receipt['format']),
                         (True, 'structure', 'json'))
        self.assertEqual(session.read(state, self.g), valid)
        self.cli_run('finish', '--state', str(state))
        mutations = []
        for label, change in [
            ('missing-validation', lambda row: row.pop('validation')),
            ('failed', lambda row: row['validation'].__setitem__('passed', False)),
            ('scope', lambda row: row['validation'].__setitem__('scope', 'meaning')),
            ('format', lambda row: row['validation'].__setitem__('format', 'html')),
            ('receipt-sha', lambda row: row['validation'].__setitem__('sha256', '0' * 64)),
            ('output-sha', lambda row: row.__setitem__('output', '1' * 64)),
        ]:
            row = copy.deepcopy(valid)
            change(row['done']['vea-data-funnel'])
            mutations.append((label, row))
        for label, row in mutations:
            with self.subTest(case=label):
                self.assert_rejected(row, 'delivery-' + label + '.json')

    def test_stale_plan_and_tampered_plan_rejected(self):
        state = self.review_state()
        data = json.loads(state.read_text())
        data['plan']['recipe'] = 'video'
        self.assert_rejected(data, 'tampered-plan.json')
        data = json.loads(state.read_text())
        data['plan']['version'] = '3.2.0'
        self.assert_rejected(data, 'stale-version.json')
        data = json.loads(state.read_text())
        data['plan']['graph'] = '0' * 64
        self.assert_rejected(data, 'stale-graph.json')
        data = json.loads(state.read_text())
        data['plan']['delivery'] = {'format': 'json', 'step': [], 'guide_tokens': 1}
        data['plan']['plan_id'] = engine.digest(
            {k: v for k, v in data['plan'].items() if k != 'plan_id'})
        self.assert_rejected(data, 'bad-delivery-shape.json')


if __name__ == '__main__':
    unittest.main()
