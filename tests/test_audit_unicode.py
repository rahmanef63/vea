"""Regression tests for invisible Unicode in raw HTML titles and SRT cues."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from vea_validate import check_bytes

ROOT = Path(__file__).resolve().parents[1]
MAX = 8 * 1024 * 1024


def html_with_title(title):
    return ('<!doctype html><html><title>' + title + '</title></html>').encode('utf8')


def srt_with(cues):
    rows = []
    for index, text in enumerate(cues, 1):
        start = (index - 1) * 1000
        end = index * 1000
        rows.append(f'{index}\n00:00:{start // 1000:02d},{start % 1000:03d} --> '
                    f'00:00:{end // 1000:02d},{end % 1000:03d}\n{text}')
    return ('\n\n'.join(rows)).encode('utf8')


class UnicodeArtifacts(unittest.TestCase):
    def test_invisible_titles_and_cues_rejected(self):
        invisible = ['\u200b', '\ufeff', '\ufe0f', '\u200d', '\u00ad', '\u00a0',
                     ' \u200b\t', '\u2060']
        for value in invisible:
            with self.subTest(value=repr(value), format='html'):
                with self.assertRaises(ValueError):
                    check_bytes(html_with_title(value), 'html')
            for position in ('first', 'middle', 'last'):
                cues = ['Hello', 'World'] if position == 'first' else (
                    ['Hello', 'World'] if position == 'last' else ['One', 'Two', 'Three'])
                if position == 'first':
                    cues[0] = value
                elif position == 'middle':
                    cues[1] = value
                else:
                    cues[1] = value
                with self.subTest(value=repr(value), position=position, format='srt'):
                    with self.assertRaises(ValueError):
                        check_bytes(srt_with(cues), 'srt')
        for entity in ['&#8203;', '&#x200B;', '&ZeroWidthSpace;', '&#xFE0F;', '&nbsp;']:
            with self.subTest(entity=entity):
                with self.assertRaises(ValueError):
                    check_bytes(html_with_title(entity), 'html')
        raw = ('1\r\n00:00:00,000 --> 00:00:01,000\r\n\ufe0f\r\n').encode('utf8')
        with self.assertRaises(ValueError):
            check_bytes(raw, 'srt')

    def test_valid_visible_unicode_and_bytes_preserved(self):
        titles = ['A', '0', 'é', 'e\u0301', 'مرحبا', 'नमस्ते', '👨\u200d👩\u200d👧',
                  'क्\u200dष', '❤\ufe0f', 'A&#8203;']
        for title in titles:
            with self.subTest(title=title):
                raw = html_with_title(title)
                result = check_bytes(raw, 'html')
                self.assertTrue(result['passed'])
                self.assertEqual(result['sha256'], hashlib.sha256(raw).hexdigest())
        cues = ['0', 'é', 'e\u0301', 'مرحبا', 'नमस्ते', '👨\u200d👩\u200d👧', 'क्\u200dष', '❤\ufe0f']
        raw = srt_with(cues)
        result = check_bytes(raw, 'srt')
        self.assertTrue(result['passed'])
        self.assertEqual(result['cues'], len(cues))
        self.assertEqual(result['sha256'], hashlib.sha256(raw).hexdigest())
        bom_html = b'\xef\xbb\xbf' + html_with_title('A')
        self.assertTrue(check_bytes(bom_html, 'html')['passed'])
        self.assertEqual(check_bytes(bom_html, 'html')['sha256'],
                         hashlib.sha256(bom_html).hexdigest())
        crlf_srt = b'\xef\xbb\xbf1\r\n00:00:00,000 --> 00:00:01,000\r\nSatu\r\n\r\n' \
                   b'2\r\n00:00:01,000 --> 00:00:02,000\r\nDua\r\n'
        result = check_bytes(crlf_srt, 'srt')
        self.assertTrue(result['passed'])
        self.assertEqual(result['cues'], 2)
        self.assertEqual(result['sha256'], hashlib.sha256(crlf_srt).hexdigest())
        adjacent = srt_with(['A', 'B'])
        self.assertEqual(check_bytes(adjacent, 'srt')['cues'], 2)

    def test_other_structure_checks_and_limits_unchanged(self):
        for fmt, raw in [
            ('json', b'{"v":0}'), ('html', html_with_title('A')),
            ('srt', srt_with(['Hello'])),
        ]:
            self.assertTrue(check_bytes(raw, fmt)['passed'])
        for fmt, raw in [
            ('json', b'{"v":1,"v":2}'), ('json', b'{"v":NaN}'),
            ('json', b'{"v":Infinity}'), ('json', b'{"v":1e9999}'),
            ('html', b'<html><title>A</title>'),
            ('html', b'<html><title>A</title><body><form></body></html>'),
            ('html', '<html><title>A</title></html>\u200b'.encode('utf8')),
            ('srt', b'1\n00:00:01,000 --> 00:00:00,500\nA'),
            ('srt', b'1\n00:00:00,000 --> 00:00:01,000\nA\n\n'
                    b'2\n00:00:00,500 --> 00:00:02,000\nB'),
        ]:
            with self.subTest(fmt=fmt, raw=raw[:40]):
                with self.assertRaises(ValueError):
                    check_bytes(raw, fmt)
        exact = b'1' + b' ' * (MAX - 1)
        self.assertTrue(check_bytes(exact, 'json')['passed'])
        with self.assertRaises(ValueError):
            check_bytes(exact + b' ', 'json')

    def test_verify_delivery_invisible_rejected_without_state_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            cli = ROOT / 'vea.py'

            def run(*args, code=0):
                proc = subprocess.run([sys.executable, str(cli), *args], cwd=work,
                                      capture_output=True, text=True, timeout=15)
                self.assertEqual(proc.returncode, code, proc.stderr)
                return proc.stdout, proc.stderr

            for task, fmt, good in [
                ('formulir', 'html', html_with_title('Visible')),
                ('geser subtitle', 'srt', srt_with(['Visible'])),
            ]:
                with self.subTest(fmt=fmt):
                    state = work / ('job-' + fmt + '.json')
                    run('adapt', task, '--format', fmt, '--state', str(state))
                    plan = json.loads(state.read_text())
                    step = plan['plan']['delivery']['step']
                    dummy = work / 'dummy.txt'
                    dummy.write_bytes(b'checked prerequisite')
                    for group in plan['plan']['stages']:
                        if step in group:
                            break
                        for earlier in group:
                            run('verify', earlier, '--artifact', str(dummy),
                                '--state', str(state))
                    bad = work / ('bad.' + fmt)
                    bad.write_bytes(html_with_title('\ufe0f') if fmt == 'html'
                                    else srt_with(['\ufe0f']))
                    before = state.read_bytes()
                    _, error = run('verify', step, '--artifact', str(bad),
                                   '--state', str(state), code=2)
                    self.assertNotIn('Traceback', error)
                    self.assertEqual(state.read_bytes(), before)
                    output = work / ('good.' + fmt)
                    output.write_bytes(good)
                    receipt = json.loads(run('verify', step, '--artifact', str(output),
                                             '--state', str(state))[0])['validation']
                    self.assertTrue(receipt['passed'])
                    self.assertEqual(receipt['scope'], 'structure')
                    run('finish', '--state', str(state))


if __name__ == '__main__':
    unittest.main()
