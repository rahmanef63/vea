import copy
import http.client
import io
import json
from pathlib import Path
import random
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch
from xml.etree import ElementTree
from zipfile import ZipFile

import maker
import vea
from maker import deck, invoice, metrics, page, rules, server

example = rules.example


def problems(name, spec):
    try:
        maker.make(name, spec)
    except maker.Rejected as error:
        return {p['path']: p['problem'] for p in error.problems}
    return {}


def fill(rule, rng, long):
    """Build a schema-shaped value at a size limit."""
    kind = rule['type']
    if kind == 'enum':
        return rng.choice(rule['values'])
    if kind == 'boolean':
        return rng.random() < .5
    if kind in ('number', 'integer'):
        return rule['max'] if long else rule['min']
    if kind == 'string':
        fixed = dict(date='2026-12-21', url='https://kopi.example/a?b=1&c="', email='a@kopi.example', phone='+62 811 0000 1234')
        if 'format' in rule:
            return fixed[rule['format']].replace('"', '%22')
        size = rule['max'] if long else rule.get('min', 1)
        words = ''
        while len(words) < size:
            words += rng.choice(['kopi', 'dan', '<b>&"', 'mempertanggungjawabkan', "Rp5'000", 'é–“”', 'W'*9])+' '
        return words[:size].strip().ljust(rule.get('min', 1), 'x') or 'x'
    if kind == 'array':
        return [fill(rule['items'], rng, long) for _ in range(rule['max'] if long else rule['min'])]
    fields = rule.get('fields', {})
    out = {}
    if kind == 'variants':
        out[rule['key']] = rng.choice(list(rule['variants']))
        fields = {**fields, **rule['variants'][out[rule['key']]]['fields']}
    for key, sub in fields.items():
        if sub.get('required') or rng.random() < .6:
            out[key] = fill(sub, rng, long)
    return out


class Rules(unittest.TestCase):
    def test_rules_and_code_agree(self):
        self.assertEqual(rules.names(), sorted(maker.ENGINES))
        for name in rules.names():
            book = rules.load(name)
            self.assertEqual(set(book['checks']), set(maker.ENGINES[name].CHECKS))
            text = maker.guide(name)
            self.assertNotRegex(text, r'\{\w+\}')
            for key in rules.schema(book)['properties']:
                self.assertIn(f'`{key}`', text)

    def test_same_input_same_bytes(self):
        for name in rules.names():
            spec = example(name)
            before = copy.deepcopy(spec)
            raw, report = maker.make(name, spec)
            self.assertEqual(spec, before)
            self.assertEqual((raw, report), maker.make(name, json.loads(json.dumps(spec))))
            ext = report['filename'].rsplit('.', 1)[1]
            self.assertEqual(raw, (rules.HOME/name/f'example.{ext}').read_bytes())

    def test_every_problem_in_one_reply(self):
        spec = example('invoice')
        spec.update(issue_date='2026-02-30', currency='BTC', total=5)
        spec['seller']['name'] = '[Nama Anda]'
        del spec['items'][0]['unit_price']
        self.assertEqual(set(problems('invoice', spec)), {'issue_date', 'currency', 'total', 'seller.name', 'items[0].unit_price'})

    def test_wrong_shapes_are_rejected(self):
        for value in (None, [], 'x', 5, float('nan'), True, {'a': 1}):
            for name in rules.names():
                for key in rules.load(name)['fields']:
                    spec = example(name)
                    spec[key] = value
                    try:
                        maker.make(name, spec)
                    except ValueError:
                        pass
        for bad in (None, [], 'x', {'notes': 'x'*70000}):
            with self.assertRaises(ValueError):
                maker.make('invoice', bad)
        with self.assertRaises(ValueError):
            maker.make('../invoice', {})

    def test_control_and_direction_characters(self):
        for text in ('a\x00b', 'abc\u202egnp', 'a\ud800'):
            spec = example('invoice')
            spec['buyer']['name'] = text
            self.assertIn('buyer.name', problems('invoice', spec))

    def test_limits_never_crash(self):
        rng = random.Random(7)
        for name in rules.names():
            fields = dict(type='object', fields=rules.load(name)['fields'])
            made = 0
            for i in range(60):
                try:
                    maker.make(name, fill(fields, rng, i % 2))
                    made += 1
                except ValueError as error:
                    self.assertNotIn('defect', str(error))
            if name == 'landing-page':
                self.assertGreater(made, 5)

    def test_patch(self):
        spec = dict(items=[dict(q=1), dict(q=2)], notes='x')
        out = rules.patch(spec, {'items[0].q': 5, 'items[2]': dict(q=3), 'notes': None, 'payment.bank': 'BCA'})
        self.assertEqual(out, dict(items=[dict(q=5), dict(q=2), dict(q=3)], payment=dict(bank='BCA')))
        self.assertEqual(spec['items'][0]['q'], 1)
        for path in ('items[9].q', 'items.q', '', 'a..b', 'a b', '[0]', 'items[4]', 'items[-1]'):
            with self.assertRaises(ValueError):
                rules.patch(spec, {path: 1})


class Invoice(unittest.TestCase):
    def test_money(self):
        spec = example('invoice')
        spec.update(currency='USD', language='en', discount_percent=12.5, tax_percent=11, paid_amount=0,
                    items=[dict(description='Work', quantity=1.333, unit_price=99.99)], stated_total=129.46)
        raw, report = maker.make('invoice', spec)
        # 133.29 - 16.66 = 116.63, plus 12.83 tax. Each step rounds half up.
        self.assertEqual(report['summary']['total'], 'USD 129.46')
        self.assertIn('USD 12.83', invoice.read_back(raw))

    def test_stated_total(self):
        spec = dict(example('invoice'), stated_total=5000000)
        self.assertIn('Rp5.300.000', problems('invoice', spec)['stated_total'])
        maker.make('invoice', dict(spec, stated_total=5300000))

    def test_dates_deposit_and_fractions(self):
        spec = dict(example('invoice'), due_date='2026-12-01', paid_amount=9000000)
        self.assertEqual(set(problems('invoice', spec)), {'due_date', 'paid_amount'})
        spec = example('invoice')
        spec['items'][0]['unit_price'] = 10.5
        self.assertIn('items[0].unit_price', problems('invoice', spec))

    def test_unsupported_letters(self):
        spec = example('invoice')
        spec['buyer']['name'] = '株式会社'
        self.assertIn('U+682A', problems('invoice', spec)['glyphs'])

    def test_file_structure(self):
        spec = example('invoice')
        spec['items'] *= 30
        spec['paid_amount'] = 0
        raw, _ = maker.make('invoice', spec)
        start = int(re.search(rb'startxref\n(\d+)', raw).group(1))
        self.assertTrue(raw[start:].startswith(b'xref'))
        for i, offset in enumerate(re.findall(rb'(\d{10}) 00000 n', raw), 1):
            self.assertTrue(raw[int(offset):].startswith(f'{i} 0 obj'.encode()))
        for length, body in re.findall(rb'/Length (\d+) >>\nstream\n(.*?)\nendstream', raw, re.S):
            self.assertEqual(int(length), len(body))
        self.assertGreater(raw.count(b'/Type /Page /'), 1)

    def test_a_wrong_amount_is_caught(self):
        real = invoice.money
        with patch.object(invoice, 'render', wraps=invoice.render) as render:
            def shifted(rules_, spec, sums):
                with patch.object(invoice, 'money', lambda v, s: real(v+1, s)):
                    return render.temp(rules_, spec, sums)
            render.temp = render._mock_wraps
            render.side_effect = shifted
            self.assertIn('arithmetic', problems('invoice', example('invoice')))


class Page(unittest.TestCase):
    def test_supplied_text_cannot_become_markup(self):
        spec = example('landing-page')
        spec['headline'] = '<script>alert(1)</script><img src=x>'
        spec['sections'][0]['items'][0]['name'] = '"><svg onload=alert(1)>'
        raw, _ = maker.make('landing-page', spec)
        tags = {t for t, _ in page.parsed(dict(raw=raw)).tags}
        self.assertFalse(tags & {'script', 'svg', 'img'})
        for url in ('javascript:alert(1)', 'data:text/html,x', 'https://a.example/"onx=', '//a.example', 'http://localhost'):
            self.assertIn('cta.href', problems('landing-page', dict(spec, cta=dict(label='Buka', href=url))))

    def test_action_target(self):
        spec = example('landing-page')
        self.assertEqual(maker.make('landing-page', spec)[1]['summary']['button_leads_to'], 'https://wa.me/6281100001234')
        spec['contact'] = dict(address='Bandung')
        self.assertIn('cta.href', problems('landing-page', spec))
        spec['contact'] = dict(email='halo@kopi.example')
        self.assertEqual(maker.make('landing-page', spec)[1]['summary']['button_leads_to'], 'mailto:halo@kopi.example')

    def test_every_style_passes(self):
        for look in ('split', 'poster'):
            for accent in rules.load('landing-page')['palette']:
                maker.make('landing-page', dict(example('landing-page'), look=look, accent=accent))


class Deck(unittest.TestCase):
    def test_overflow_is_reported(self):
        spec = example('pitch-deck')
        spec['slides'][0]['title'] = 'W'*45+' '+'W'*44
        self.assertIn('slides[0].title', problems('pitch-deck', spec))

    def test_story_rules(self):
        spec = example('pitch-deck')
        spec['slides'][0]['topic'] = 'other'
        spec['slides'][2]['title'] = spec['slides'][1]['title'].upper()
        self.assertEqual(set(problems('pitch-deck', spec)), {'slides', 'slides[2].title'})
        spec = example('pitch-deck')
        del spec['slides'][2]['source']
        self.assertIn('slides[2].source', problems('pitch-deck', spec))

    def test_text_is_readable_on_both_backgrounds(self):
        for name, tone in rules.load('pitch-deck')['palette'].items():
            self.assertGreaterEqual(page.ratio('#FFFFFF', tone['solid']), 4.5)
            self.assertGreaterEqual(page.ratio(deck.BRIGHT[name], deck.BASE['dark']['bg']), 4.5)
        for base in deck.BASE.values():
            self.assertGreaterEqual(page.ratio(base['muted'], base['bg']), 4.5)

    def test_titles_are_real_titles(self):
        raw, report = maker.make('pitch-deck', dict(example('pitch-deck'), background='dark'))
        with ZipFile(io.BytesIO(raw)) as z:
            for i in range(1, report['summary']['slides']+1):
                tree = ElementTree.fromstring(z.read(f'ppt/slides/slide{i}.xml'))
                self.assertEqual(len(list(tree.iter('{http://schemas.openxmlformats.org/presentationml/2006/main}ph'))), 1)


class Metrics(unittest.TestCase):
    def test_wrap_keeps_every_character(self):
        text = 'Satu dua mempertanggungjawabkannya tiga\nempat'
        lines = metrics.wrap(text, 60, 10)
        self.assertEqual(''.join(lines).replace(' ', ''), re.sub(r'\s', '', text))
        self.assertTrue(all(metrics.width(x, 10) <= 60 for x in lines))


class Service(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix='vea make ')
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)

    def rpc(self, store, method, **params):
        raw = json.dumps(dict(jsonrpc='2.0', id=1, method=method, params=params)).encode()
        return server.handle(raw, store)['result']

    def tool(self, store, name, **arguments):
        result = self.rpc(store, 'tools/call', name=name, arguments=arguments)
        text = result['content'][0]['text']
        return result['isError'], json.loads(text) if text.startswith('{') else text

    def test_start_make_revise(self):
        store = server.Folder(self.work)
        hello = self.rpc(store, 'initialize', protocolVersion='2025-06-18')
        self.assertIn('vea_make', hello['instructions'])
        self.assertEqual([t['name'] for t in self.rpc(store, 'tools/list')['tools']], ['vea_start', 'vea_make', 'vea_revise', 'vea_agent'])
        failed, text = self.tool(store, 'vea_start', skill='invoice')
        self.assertFalse(failed)
        self.assertIn('## Never', text)
        spec = json.loads(text.split('```json\n')[1].split('```')[0])
        failed, first = self.tool(store, 'vea_make', skill='invoice', spec=spec)
        self.assertFalse(failed)
        self.assertTrue(Path(first['file']).read_bytes().startswith(b'%PDF'))
        failed, second = self.tool(store, 'vea_revise', id=first['id'], changes={'items[1].quantity': 10, 'issue_date': '2026-12-22'})
        self.assertFalse(failed)
        self.assertEqual(second['summary'], dict(total='Rp5.000.000', amount_due='Rp4.000.000', due_date='2027-01-05'))
        self.assertTrue(Path(first['file']).exists())
        failed, text = self.tool(store, 'vea_make', skill='invoice', spec={})
        self.assertTrue(failed)
        self.assertFalse(text['made'])
        for name, args in [('vea_start', dict(skill='memory')), ('vea_make', dict(skill='invoice')), ('vea_make', dict(skill=['x'], spec={})),
                           ('vea_revise', dict(id='x', changes={'a': 1})), ('vea_revise', dict(id=first['id'], changes={'items[7].x': 1}))]:
            self.assertTrue(self.tool(store, name, **args)[0])
        self.assertEqual(len(list(self.work.iterdir())), 2)

    def test_memory_expires_and_stays_bounded(self):
        now = [0]
        store = server.Memory('https://make.example/', 10, 40000, lambda: now[0])
        ids = [store.put('invoice', {}, b'x'*9000, dict(filename='a.pdf'))['id'] for _ in range(6)]
        self.assertIsNone(store.get(ids[0]))
        self.assertTrue(store.get(ids[-1]))
        self.assertLessEqual(store.size, 40000)
        now[0] = 10
        self.assertIsNone(store.get(ids[-1]))
        self.assertEqual((store.size, len(store.rows)), (0, 0))

    def test_pace(self):
        now = [0]
        pace = server.Pace(2, lambda: now[0])
        self.assertEqual([pace.allow() for _ in range(3)], [True, True, False])
        now[0] = 60
        self.assertTrue(pace.allow())
        web = server.http(server.Memory('https://make.example'), '127.0.0.1', 0, per_minute=1)
        self.addCleanup(web.server_close)
        self.addCleanup(web.shutdown)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        codes = []
        for _ in range(2):
            link = http.client.HTTPConnection('127.0.0.1', web.server_port, timeout=10)
            link.request('POST', '/mcp', '{"jsonrpc":"2.0","id":1,"method":"ping"}', {'Content-Type': 'application/json'})
            answer = link.getresponse()
            codes.append((answer.status, answer.headers['Retry-After']))
            link.close()
        self.assertEqual(codes, [(200, None), (429, '60')])

    def test_http(self):
        store = server.Memory('https://make.example')
        web = server.http(store, '127.0.0.1', 0, ['https://ok.example'])
        self.addCleanup(web.server_close)
        self.addCleanup(web.shutdown)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        def ask(method, path, body=None, **headers):
            link = http.client.HTTPConnection('127.0.0.1', web.server_port, timeout=10)
            link.request(method, path, body, {k.replace('_', '-'): v for k, v in headers.items()})
            answer = link.getresponse()
            data = answer.read()
            link.close()
            return answer.status, data, answer.headers
        js = dict(Content_Type='application/json')
        with patch('sys.stderr', new=io.StringIO()) as err:
            for name in rules.names():
                body = json.dumps(dict(jsonrpc='2.0', id=1, method='tools/call', params=dict(name='vea_make', arguments=dict(skill=name, spec=example(name)))))
                status, data, _ = ask('POST', '/mcp', body, **js)
                self.assertEqual(status, 200)
                made = json.loads(json.loads(data)['result']['content'][0]['text'])
                status, raw, headers = ask('GET', made['file'].removeprefix('https://make.example'))
                self.assertEqual((status, raw), (200, maker.make(name, example(name))[0]))
                self.assertEqual(headers['Cache-Control'], 'private, no-store')
                if name == 'landing-page':
                    self.assertIn("default-src 'none'", headers['Content-Security-Policy'])
                    self.assertIn('sandbox', headers['Content-Security-Policy'])
                self.assertEqual(ask('GET', made['file'].removeprefix('https://make.example')+'x')[0], 404)
            ping = json.dumps(dict(jsonrpc='2.0', id=1, method='ping'))
            self.assertEqual(ask('POST', '/mcp', ping, Origin='https://evil.example', **js)[0], 403)
            self.assertEqual(ask('POST', '/mcp', ping, Origin='https://ok.example', **js)[0], 200)
            self.assertEqual(ask('POST', '/mcp', ping, Content_Type='text/plain')[0], 415)
            self.assertEqual(ask('POST', '/mcp', json.dumps(dict(jsonrpc='2.0', method='notifications/initialized')), **js)[0], 202)
            self.assertEqual(ask('POST', '/mcp', b'', Content_Length='999999', **js)[0], 413)
            self.assertEqual(ask('GET', '/mcp')[0], 405)
            self.assertEqual(ask('GET', '/f/../../etc/passwd')[0], 404)
            self.assertEqual(ask('GET', '/health')[0], 200)
        self.assertEqual(err.getvalue(), '')

    def test_command_line_from_checkout_and_bundle(self):
        with ZipFile(vea.ROOT/'vea.skill') as z:
            z.extractall(self.work)
        spec = self.work/'spec.json'
        spec.write_text(json.dumps(example('invoice')), encoding='utf8')
        for script in (vea.ROOT/'vea.py', self.work/'vea/scripts/vea_cli.py'):
            def run(*args, **extra):
                return subprocess.run([sys.executable, str(script), *args], cwd=self.work, capture_output=True, text=True, timeout=20, **extra)
            made = json.loads(run('make', 'invoice', '--spec', str(spec)).stdout)
            self.assertEqual(Path(made['file']).read_bytes(), (rules.HOME/'invoice/example.pdf').read_bytes())
            self.assertIn('pitch-deck', run('make').stdout)
            self.assertEqual(run('make', 'invoice', '--guide').stdout, maker.guide('invoice'))
            bad = run('make', 'invoice', '--spec', '-', input='{}')
            self.assertEqual((bad.returncode, bad.stdout), (2, ''))
            self.assertIn('issue_date', bad.stderr)
            listed = run('mcp', '--make', input='{"jsonrpc":"2.0","id":1,"method":"tools/list"}\n')
            self.assertEqual(len(json.loads(listed.stdout)['result']['tools']), 4)


if __name__ == '__main__':
    unittest.main()
