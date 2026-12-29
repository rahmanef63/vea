"""Synthetic discovery regressions, independent of guide loading and planning."""
import json
from pathlib import Path
import unittest

import vea
import vea_engine as engine
import vea_mcp as mcp


class BilingualSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = vea.graph()

    def page(self, query, pack=''):
        args = {'query': query, 'pack': pack}
        result = mcp.call('search', args, self.graph, self.fail, compact=True)
        ranked = [k for k in engine.lookup(self.graph, **args) if k != 'memory']
        # Inspect Python order directly, before JSON transports can sort keys.
        self.assertEqual(list(result['skills']), ranked[:8])
        self.assertEqual(result['next_offset'], 8 if len(ranked) > 8 else None)
        return ranked[:8]

    def test_new_design_direction(self):
        key = 'reincarnation'
        for query in ('Rombak tampilan website lama', 'revamp the website', 'eksplorasi desain baru',
                      'explore a new design direction', 'Rombak desain aplikasi kasir'):
            with self.subTest(query=query):
                self.assertEqual(self.page(query)[0], key)
                self.assertEqual(engine.ranker.intents(self.graph, query), [key])
        self.assertEqual(engine.resolve(self.graph, 'reinkarnasi'), key)
        self.assertEqual(engine.ranker.intents(self.graph, 'jangan rombak tampilan website'), [])
        self.assertEqual(self.page('overhaul our app interface')[0], key)
        # Generic nouns alone never nominate it, so an ordinary search ranks as before.
        for query in ('website', 'design', 'app design', 'website baru', 'audit website', 'konsep video',
                      'perbaiki tampilan', 'rombak kode backend', 'redesign website'):
            with self.subTest(query=query):
                self.assertNotIn(key, engine.lookup(self.graph, query))
        # Nearby work keeps its own guide, and the redesign recipe stays the default for a layout.
        for query, skill in (('audit ui halaman checkout', 'ui-audit'), ('desain ui aplikasi', 'vea-design-ui'),
                             ('responsive landing page', 'vea-quality-responsive')):
            with self.subTest(query=query):
                self.assertEqual(self.page(query)[0], skill)
                self.assertNotIn(key, engine.ranker.intents(self.graph, query))
        for query in ('redesign', 'redesign this screen', 'desain ulang'):
            self.assertEqual(engine.suggest(query), 'redesign')
            self.assertNotIn(key, engine.ranker.intents(self.graph, query))
        self.assertNotIn(key, engine.plan(self.graph, 'redesign', profile='full')['dependencies'])

    def test_audit_queries(self):
        # Only query/target data from VEA-30-Tugas-60-Kueri.csv. The original
        # results column was unordered and is unsuitable for a top-1 baseline.
        fixture = Path(__file__).with_name('search_queries.json')
        cases = json.loads(fixture.read_text(encoding='utf-8'))
        self.assertEqual(len(cases), 30)
        for language in ('id', 'en'):
            self.assertEqual(len({case[language] for case in cases.values()}), 30)
            for task, case in cases.items():
                with self.subTest(language=language, task=task):
                    page = self.page(case[language])
                    self.assertIn(case['skill'], page)
                    if task == 'voice':
                        # Both requests contain two explicit audio deliverables.
                        self.assertEqual(set(page[:2]), {'vea-video-voice', 'vea-audio-sfx'})
                    else:
                        self.assertEqual(page[0], case['skill'])

    def test_context_disambiguation(self):
        for query, expected in (
            ('tinjau PR backend saat pindah halaman', 'code-review'),
            ('nilai navigasi halaman pembayaran di HP', 'ui-audit'),
            ('verify claims in draft', 'vea-research-facts'),
            ('buat pilihan ganda ekosistem laut', 'vea-education-assessment'),
            ('prioritize complaints and customer requests', 'vea-support-triage'),
            ('penawaran kerja sama sponsor', 'vea-sales-proposal'),
            ('animate a lower third for broadcast', 'vea-video-motion'),
        ):
            with self.subTest(query=query):
                self.assertEqual(self.page(query)[0], expected)

    def test_paraphrases(self):
        for skill, indonesian, english in (
            ('video-clip', 'cuplikan dari wawancara kemarin', 'reel of the best highlights'),
            ('video-motion', 'diagram penjualan dibuat bergerak', 'animated bar graphs'),
            ('video-edit', 'ubah rekaman ke 9:16', 'please reframe my footage'),
            ('code-frontend', 'formulir registrasi peserta', 'sign-up form for a workshop'),
            ('code-frontend', 'halaman reservasi kursi', 'build a booking page for concerts'),
            ('data-quality', 'cocokkan jumlah transaksi', 'reconciliation of refunded orders'),
            ('design-tokens', 'kontras teks dan latar', 'colour contrast for disabled buttons'),
            ('design-visual', 'pamflet untuk sekolah', 'design flyers for a festival'),
            ('education-lesson', 'cara mengajarkan desimal', 'teaching long division'),
            ('research-synthesis', 'ringkasan transkrip riset', 'summarise guest interviews'),
            ('sales-discovery', 'rapat dengan calon klien', 'plan a meeting with prospects'),
            ('ops-sop', 'daftar tilik penutupan toko', 'warehouse closing checklists'),
        ):
            for query in (indonesian, english):
                with self.subTest(query=query):
                    self.assertEqual(self.page(query)[:1], ['vea-' + skill])

    def test_context_changes_priority(self):
        for query, skill in (
            ('support ticket for booking page', 'vea-support-triage'),
            ('reply to a support ticket', 'vea-support-reply'),
            ('tinjau halaman pemesanan', 'ui-audit'),
            ('translate booking page', 'vea-localize-interface'),
            ('review code for booking page', 'code-review'),
            ('interview questions', 'vea-research-interview'),
            ('video review checklist', 'vea-video-audit'),
            ('vertical product video', 'vea-video-product'),
            ('SVG animation for a chart', 'vea-code-animation'),
            ('quiz for teaching fractions', 'vea-education-assessment'),
        ):
            with self.subTest(query=query):
                self.assertEqual(self.page(query)[:1], [skill])

    def test_unrelated_or_negated_terms(self):
        for query, unrelated in (
            ('reel pancing', 'video-clip'),
            ('posterity', 'design-visual'),
            ('crop a photo', 'video-edit'),
            ('grafik statis tanpa animasi', 'video-motion'),
            ('chart without animation', 'video-motion'),
            ('reconcile with family', 'data-quality'),
            ('jadwal pertemuan kelas', 'sales-discovery'),
            ('daftar harga tiket', 'code-frontend'),
            ('daftar peserta', 'ops-sop'),
        ):
            with self.subTest(query=query):
                self.assertNotIn('vea-' + unrelated, engine.lookup(self.graph, query))

    def test_boundaries(self):
        self.assertEqual(self.page('vea-code-ui'), ['vea-design-ui'])
        self.assertEqual(self.page('poster', 'data'), [])
        self.assertEqual(self.page('memory'), [])
        self.assertEqual(self.page('vea-memory'), [])
        self.assertNotIn('memory', engine.lookup(self.graph, 'memory checklist'))
        for query in ('poster', 'daftar periksa', 'registration form', 'reel highlights'):
            with self.subTest(query=query):
                self.assertTrue(self.page(query))
                self.assertEqual(engine.ranker.intents(self.graph, query), [])
