"""Counterfactual public search checks. No provider, execution or Memory reads."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest
import vea
import vea_engine as engine

ROOT = Path(__file__).resolve().parents[1]


class SearchExclusions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = vea.graph()

    def test_negated_terms_do_not_supply_scores_or_phrases(self):
        for query, requested, blocked in (
            ("Jangan bikin grafik dulu. Periksa data transaksi untuk duplikasi dan nilai yang hilang.",
             "Periksa data transaksi untuk duplikasi dan nilai yang hilang.", "vea-data-chart"),
            ("No SEO optimization. Make this draft sound more human while preserving the facts.",
             "Make this draft sound more human while preserving the facts.", "vea-growth-seo"),
            ("Audit UI tanpa rombak website", "Audit UI", "reincarnation"),
            ("check code, skip interview questions", "check code", "vea-research-interview"),
            ("ＪＡＮＧＡＮ edit video. cek fakta", "cek fakta", "vea-video-edit"),
            ("Don’t write a script. Debug this crash", "Debug this crash", "vea-video-script"),
        ):
            with self.subTest(query=query):
                expected = engine.ranker.rank(self.graph, requested)
                self.assertTrue(expected)
                expected = [row for row in expected if row["skill"] != blocked]
                self.assertEqual(engine.ranker.rank(self.graph, query), expected)
                self.assertEqual(engine.lookup(self.graph, query), [row["skill"] for row in expected])

    def test_only_negations_do_not_list_entire_catalog(self):
        for query in ("jangan rombak website", "no SEO", "skip the chart", "jangan baca memori"):
            with self.subTest(query=query):
                self.assertEqual(engine.lookup(self.graph, query), [])
                self.assertEqual(engine.ranker.rank(self.graph, query), [])

    def test_native_reference_hashes(self):
        # Keep stale source pins visible even on CI machines without Rust.
        pins = json.loads((ROOT / "native/source-pins.json").read_bytes())
        self.assertTrue({"vea_rank.py", "vea.py", "graph.json", "catalog.json"} <= pins.keys())
        for path, digest in pins.items():
            with self.subTest(path=path):
                self.assertEqual(hashlib.sha256((ROOT / path).read_bytes()).hexdigest(), digest)

    def test_ordered_and_mapping_interfaces(self):
        def search(*args):
            raw = subprocess.check_output([sys.executable, str(ROOT / "vea.py"), "search", *args])
            return json.loads(raw)
        query = "No SEO. Review code instead."
        plain, explain = search(query), search(query, "--explain")
        self.assertIsInstance(plain, dict)
        self.assertEqual(set(plain), {r["skill"] for r in explain})
        self.assertEqual(explain[0]["skill"], "code-review")
        self.assertNotIn("vea-growth-seo", plain)
        self.assertEqual(search("reinkarnasi", "--explain"), [{"skill": "reincarnation", "exact": True}])

    def test_named_exclusions_reach_routes_and_recipes(self):
        for query, banned in (
            ('Audit UI without ui-audit', {'ui-audit'}),
            ('Use video-motion, skip video-motion', {'vea-video-motion'}),
            ('Jangan gunakan code-review, ui-audit, atau video-caption.',
             {'code-review', 'ui-audit', 'vea-video-caption'}),
            ('Skip both code-review and ui-audit', {'code-review', 'ui-audit'}),
            ('Audit UI. Do NOT combine with code-review', {'code-review'}),
            ('Build a website without code-review', {'code-review'}),
            ('Buat website tanpa frontend', {'vea-code-frontend'}),
            ('Make a video without video-script', {'vea-video-script'}),
        ):
            with self.subTest(query=query):
                self.assertTrue(banned.isdisjoint(engine.lookup(self.graph, query)))
                plan = vea.select(query, [], False, False)
                self.assertTrue(banned.isdisjoint(plan['selected_ids']))
                if 'website' in query or 'Make a video' in query:
                    self.assertEqual(plan['selected_ids'], [])
        self.assertEqual(vea.select('Skip ui-audit, review kode', [], False, False)['selected_ids'],
                         ['code-review'])

    def test_reminder_and_defect_search(self):
        for q, top in (
            ('Do not forget the code review', 'code-review'),
            ('Saya tidak tahu cara melakukan audit UI', 'ui-audit'),
            ('How can we avoid duplicate records?', 'vea-data-quality'),
            ('Periksa tabel supaya tidak ada duplikat', 'vea-data-quality'),
        ):
            self.assertEqual(engine.lookup(self.graph, q)[0], top)
        for q in ('How do I avoid code-review?', "Don't forget to skip code-review"):
            self.assertNotIn('code-review', engine.lookup(self.graph, q))

    def test_defects_do_not_supply_global_route_cues(self):
        for q, target in (
            ('Check data quality, no missing values should remain.', 'vea-data-quality'),
            ('Check data quality and avoid duplicate records.', 'vea-data-quality'),
            ('Review code for missing values', 'code-review'),
        ):
            self.assertEqual(vea.select(q, [], False, False)['selected_ids'], [target])
            self.assertEqual(engine.lookup(self.graph, q)[0], target)
        self.assertNotIn('vea-data-quality', engine.lookup(
            self.graph, 'How can we avoid missing values, skip data-quality'))

    def test_negative_id_list_is_not_a_positive_intent(self):
        for q in ['Build a website', 'Make a video']:
            full = vea.select(q, [], False, False)['selected_ids']
            self.assertTrue(full)
            self.assertEqual(vea.select(q + ', skip SEO, data-quality',
                                        [], False, False)['selected_ids'], full)

    def test_all_catalog_names_veto_the_parent(self):
        for name, key in engine.index(self.graph).items():
            if key == 'memory':
                continue
            with self.subTest(name=name):
                clause = engine.ranker.exclusions('skip ' + name)
                self.assertIn(key, engine.ranker.blocked(self.graph, clause))
                query = key + ', skip ' + name
                self.assertNotIn(key, engine.lookup(self.graph, query))
                self.assertNotIn(key, vea.select(query, [], False, False)['selected_ids'])

    def test_filter_all_rows_keep_allowed_skill(self):
        for query, allowed, forbidden in (
            ('Audit UI. Leave the SEO checks out.', 'ui-audit', 'vea-growth-seo'),
            ('Pilih grafik dari data, tak perlu hitung konversi per tahap.', 'vea-data-chart', 'vea-data-funnel'),
            ('Write a customer reply, avoid prioritizing tickets by urgency.',
             'vea-support-reply', 'vea-support-triage'),
            ('Periksa kode, nggak perlu memperbarui frontend.', 'code-review', 'vea-code-frontend'),
            ('Prepare a client quote with pricing and scope. Skip buyer discovery.',
             'vea-sales-proposal', 'vea-sales-discovery'),
            ('Jangan bikin diagram. Periksa data transaksi untuk duplikasi.',
             'vea-data-quality', 'vea-data-chart'),
        ):
            with self.subTest(query=query):
                matches = engine.lookup(self.graph, query)
                self.assertEqual(matches[0], allowed)
                self.assertNotIn(forbidden, matches)
                self.assertNotIn(forbidden, vea.select(query, [], False, False)['selected_ids'])
                self.assertNotIn('memory', matches)

    def test_omit_is_structured_and_fails_closed(self):
        def cli(*args, status=0):
            result = subprocess.run([sys.executable, str(ROOT / 'vea.py'), 'search', *args],
                                    capture_output=True, timeout=10)
            self.assertEqual(result.returncode, status)
            if status:
                self.assertFalse(result.stdout)
                self.assertIn(b'Unknown --omit ID', result.stderr)
                return
            self.assertFalse(result.stderr)
            return json.loads(result.stdout)
        before = cli('video', '--explain')
        self.assertGreater(len(before), 2)
        after = cli('video', '--omit', 'video-edit', '--omit=video-caption', '--explain')
        expected = [x for x in before if x['skill'] not in {'vea-video-edit', 'vea-video-caption'}]
        self.assertEqual(after, expected)
        self.assertEqual(cli('ui-audit', '--omit', 'vea-design-audit'), {})
        self.assertEqual(cli('vea-ui', '--omit=design-ui', '--explain'), [])
        cli('video', '--omit', 'not-a-guide', status=2)

    def test_coordinated_denials_include_memory_without_loading_it(self):
        for query in ('Do not use ui-audit, memory and code-review',
                      'jangan pakai ui-audit, memori',
                      'jangan ٢ dengan memori',
                      'Jangan SEO, memori saya',
                      'Skip seo, my personal memory',
                      'No SEO, “memory” and code-review',
                      'No SEO, "memory" and code-review',
                      'Skip SEO, the private memory or code-review please',
                      'Tanpa video-caption, memori atau frontend dulu'):
            for ids in ([], ['memory']):
                with self.subTest(query=query, ids=ids):
                    plan = vea.select(query, ids, True, False)
                    self.assertEqual(plan['memory'], 'denied')
                    self.assertEqual(plan['selected_ids'], [])
                    self.assertEqual(engine.lookup(self.graph, query), [])
        self.assertEqual(vea.select('do not use CSS, recall my last session', [], True, False)['memory'],
                         'allowed')

    def test_disjunction_and_polite_suffix_do_not_restart_list(self):
        for q in ('Audit UI, skip code-review and ui-audit please',
                  'Audit UI, do not combine with the ui-audit',
                  'Audit UI. No SEO, ui-audit or code-review.',
                  'Build a website, skip seo, code-review or frontend'):
            with self.subTest(query=q):
                forbidden = {'ui-audit', 'code-review', 'vea-code-frontend'}
                self.assertTrue(forbidden.isdisjoint(engine.lookup(self.graph, q)))
                self.assertTrue(forbidden.isdisjoint(vea.select(q, [], False, False)['selected_ids']))
        for q in ('Check data quality and avoid duplicate rows',
                  'Periksa kualitas data, jangan ada duplikat'):
            self.assertEqual(engine.lookup(self.graph, q)[0], 'vea-data-quality')
            self.assertEqual(vea.select(q, [], False, False)['selected_ids'], ['vea-data-quality'])

    def test_negative_name_is_one_unit(self):
        for name, key in engine.index(self.graph).items():
            if key != 'memory':
                with self.subTest(name=name):
                    self.assertEqual(engine.ranker.blocked(
                        self.graph, engine.ranker.exclusions('skip ' + name)), {key})
        query = 'review code, skip vea-code-ui-audit'
        self.assertEqual(engine.lookup(self.graph, query), ['code-review'])
        self.assertEqual(vea.select(query, [], False, False)['selected_ids'], ['code-review'])

    def test_noun_phrases_and_aliases_can_continue_a_list(self):
        for q in ('Skip SEO, ticket triage and code-review',
                  'Skip SEO, video captions or motion graphics',
                  'No SEO, code-review or the UI audit skill',
                  'Jangan gunakan SEO, grafis gerak atau prioritas tiket dulu'):
            with self.subTest(query=q):
                self.assertEqual(engine.lookup(self.graph, q), [])
                self.assertEqual(vea.select(q, [], False, False)['selected_ids'], [])
        self.assertEqual(vea.select('Skip SEO, review kode', [], False, False)['selected_ids'],
                         ['code-review'])

    def test_limits_can_follow_or_defer_a_deliverable(self):
        for q, forbidden in (
            ('Frontend is out of scope. Audit UI.', 'vea-code-frontend'),
            ('Implementasi frontend di luar cakupan. Tinjau UI.', 'vea-code-frontend'),
            ('Audit UI. Hold frontend development until approval.', 'vea-code-frontend'),
            ('Audit UI. Tunda pembuatan frontend.', 'vea-code-frontend'),
            ('The video script must not be changed. Check audio sync.', 'vea-video-script'),
            ('Alih-alih membuat subtitle, audit video.', 'vea-video-caption'),
            ('Keyframes are on hold. Check data quality.', 'vea-video-motion'),
        ):
            with self.subTest(query=q):
                self.assertNotIn(forbidden, engine.lookup(self.graph, q))
                self.assertNotIn(forbidden, vea.select(q, [], False, False)['selected_ids'])

    def test_explicit_prohibitions_keep_the_separate_allowed_target(self):
        for query in ('DILARANG gunakan code-review. Audit UI',
                      'code-review dilarang. Audit UI',
                      'Audit UI, code-review dilarang keras',
                      'Audit UI dilarang SEO',
                      'SEO dilarang untuk proyek ini. Audit UI',
                      'SEO dan code-review dilarang keras. Audit UI',
                      'Audit UI, code-review dilarang dipakai untuk proyek ini',
                      'Audit UI, kecualikan code-review',
                      'Audit UI, ga perlu code-review',
                      'Dilarang code-review dan SEO. Audit UI',
                      'Audit UI, disallow code-review',
                      'Audit UI, code-review is disallowed'):
            with self.subTest(query=query):
                self.assertEqual(engine.lookup(self.graph, query), ['ui-audit'])
                self.assertEqual(vea.select(query, [], False, False)['selected_ids'], ['ui-audit'])
        for task in ('Dilarang pakai code-review', 'Dilarang keras SEO',
                     'code-review dan ui-audit dilarang', 'Dilarang ui-audit dan code-review'):
            with self.subTest(task=task):
                self.assertEqual(engine.lookup(self.graph, task), [])
                self.assertEqual(vea.select(task, [], False, False)['selected_ids'], [])

    def test_question_words_alone_cannot_supply_a_fallback(self):
        for q in ('What is the square root of 225?', 'What is the capital of Sweden?',
                  'What is that?', 'Make it better please.', 'Bisa tolong cek ini?'):
            with self.subTest(q=q):
                self.assertEqual(engine.lookup(self.graph, q), [])
                self.assertEqual(engine.ranker.rank(self.graph, q), [])
        for q, key in [('What is a code review?', 'code-review'), ('Cek fakta ini', 'vea-research-facts'),
                       ('What is the cause of this error? Debugging', 'debugging')]:
            with self.subTest(q=q):
                self.assertEqual(engine.lookup(self.graph, q)[0], key)

    def test_sales_discovery_vetoes_are_not_automatic_positive_cues(self):
        for task in ('vea-sales-discovery, tanpa penggalian kebutuhan',
                     'vea-sales-discovery. Jangan gali kebutuhan pembeli.',
                     'vea-sales-discovery, skip client discovery',
                     'vea-sales-discovery, no customer discovery'):
            with self.subTest(task=task):
                self.assertNotIn('vea-sales-discovery', engine.lookup(self.graph, task))
                self.assertNotIn('vea-sales-discovery', vea.select(task, [], False, False)['selected_ids'])
        self.assertEqual(vea.select('vea-sales-discovery', [], False, False)['selected_ids'],
                         ['vea-sales-discovery'])

    def test_explicit_prohibitions_override_memory_permission(self):
        for task in ('Dilarang baca memori. Audit UI', 'Gunakan memori dilarang',
                     'Memori, SEO dan code-review dilarang keras.',
                     'Memori, SEO dan code-review dilarang untuk proyek ini. Audit UI',
                     'Memori, SEO dan code-review dilarang dalam proyek ini. Audit UI',
                     'ＤＩＬＡＲＡＮＧ pakai memori', 'Ga boleh pakai memori',
                     'Kecualikan SEO, memori dan code-review',
                     'Disallow memory', 'Memory is disallowed'):
            for ids in ([], ['memory']):
                with self.subTest(task=task, ids=ids):
                    plan = vea.select(task, ids, True, False)
                    self.assertEqual(plan['memory'], 'denied')
                    self.assertNotIn('memory', plan['selected_ids'])
        self.assertEqual(vea.select('Dilarang SEO. Baca memori.', [], True, False)['memory'], 'allowed')
        veto = 'Memori, SEO dan code-review dilarang keras.'
        self.assertEqual(vea.select(veto, [], True, False)['selected_ids'], [])
        self.assertEqual(engine.lookup(self.graph, veto), [])
        qualified = 'Memori, SEO dan code-review dilarang untuk proyek ini. Audit UI'
        self.assertEqual(vea.select(qualified, [], True, False)['selected_ids'], ['ui-audit'])
        self.assertEqual(engine.lookup(self.graph, qualified), ['ui-audit'])

    def test_unknown_list_items_do_not_authorize_memory(self):
        for task in ('Jangan SEO, triase tiket dan memori', 'Skip SEO, ticket triage and memory',
                     'No SEO, video captions or memory', 'Skip SEO, code-review or the memory skill',
                     'Skip SEO, ui-audit or memory for this task', 'No charts, x and my private memory',
                     'Tunda memori dan ui-audit', 'Memory is out of scope',
                     'Memory, SEO and code-review are out of scope',
                     'Memori sudah ada, jangan gunakan. Audit UI',
                     'Memory already exists, do not use it. Audit UI'):
            with self.subTest(task=task):
                for ids in ([], ['memory']):
                    plan = vea.select(task, ids, True, False)
                    self.assertEqual(plan['memory'], 'denied')
                    self.assertNotIn('memory', plan['selected_ids'])
        self.assertEqual(vea.select('Skip SEO. Use memory.', [], True, False)['memory'], 'allowed')

    def test_existing_subject_only_precedes_exclusion(self):
        for q in ('Lesson plan already done, do not repeat it. Prepare a quiz.',
                  'Rencana belajar sudah ada, jangan dibuat lagi. Siapkan kuis.'):
            results = engine.lookup(self.graph, q)
            self.assertIn('vea-education-assessment', results)
            self.assertNotIn('vea-education-lesson', results)
        self.assertIn('code-review', engine.lookup(self.graph, 'Review kode yang sudah ada.'))

    def test_suffix_and_prefix_apply_across_noun_lists(self):
        for q in ('No SEO, ticket triage or buyer discovery',
                  'No SEO, something else or code-review',
                  'No SEO, something else, code-review',
                  'Review code and frontend are out of scope',
                  'Skip SEO, audit security or code-review for this task',
                  'Skip SEO, code-review or audit security for this task',
                  'Skip SEO, audit security or review kode for this task',
                  'Do not use SEO, UI audit or code-review for this task',
                  'Jangan SEO, triase tiket dan memori',
                  'Memory, SEO and code-review are out of scope',
                  'Accessibility is out of scope'):
            with self.subTest(query=q):
                self.assertEqual(engine.lookup(self.graph, q), [])
                self.assertEqual(vea.select(q, [], True, False)['selected_ids'], [])
        for q, wanted in (
            ('SEO dan frontend di luar lingkup. Audit UI', 'ui-audit'),
            ('Frontend and SEO are out of scope. Audit UI', 'ui-audit'),
            ('Review kode yang sudah ada, jangan pake SEO', 'code-review'),
            ('Postpone SEO and review code', 'code-review'),
        ):
            with self.subTest(query=q):
                self.assertEqual(engine.lookup(self.graph, q), [wanted])
                self.assertEqual(vea.select(q, [], False, False)['selected_ids'], [wanted])

    def test_independent_actions_and_objects_compose(self):
        for query, expected in (
            ('Perjelas artikel tentang etika kerja', 'clear-writing'),
            ('Simplify a draft about city zoning', 'clear-writing'),
            ('Prepare questions for talking to new neighbors', 'vea-research-interview'),
            ('Saya akan berbincang dengan petani. Siapkan pertanyaan.', 'vea-research-interview'),
            ('Rombak aplikasi lama, purwarupa HTML saja', 'reincarnation'),
            ('Reimagine the design of our site, HTML prototype only', 'reincarnation'),
        ):
            with self.subTest(query=query):
                self.assertEqual(engine.lookup(self.graph, query)[0], expected)
                if expected == 'reincarnation':
                    self.assertNotIn('vea-code-frontend', engine.lookup(self.graph, query))
                    self.assertEqual(vea.select(query, [], False, False)['selected_ids'], [expected])
        self.assertIn('vea-code-frontend', engine.lookup(
            self.graph, 'Reincarnation prototype-only HTML and frontend'))
        for q in ('Build an HTML prototype only', 'Purwarupa HTML saja',
                  'Audit UI. Jangan rombak aplikasi atau buat purwarupa.'):
            self.assertNotIn('reincarnation', engine.lookup(self.graph, q))

    def test_prototype_format_never_creates_implicit_build_permission(self):
        for query in (
            'Buat website, prototipe HTML saja',
            'Redesign a website, HTML prototype only',
            'Prototype-only HTML for the existing site with three visual directions',
            'Explore design directions for the current site, standalone HTML prototype only',
        ):
            with self.subTest(query=query):
                self.assertNotIn('vea-code-frontend', engine.lookup(self.graph, query))
                self.assertNotIn('vea-code-frontend', vea.select(query, [], False, False)['selected_ids'])
                result = subprocess.run([sys.executable, str(ROOT / 'vea.py'), 'start', query, '--json'],
                                        capture_output=True, timeout=10)
                if result.returncode:
                    self.assertIn(b'No clear workflow', result.stderr)
                else:
                    self.assertNotIn('vea-code-frontend', json.loads(result.stdout)['dependencies'])
        self.assertNotIn('reincarnation', vea.select(
            'Rethink the design, standalone HTML', [], False, False)['selected_ids'])
        self.assertIn('vea-code-frontend', vea.select(
            'Reincarnation HTML prototype only, use frontend', [], False, False)['selected_ids'])

    def test_unknown_limits_stop_a_recipe_and_deferrals_veto_all_rows(self):
        for q, blocked in (
            ('Make a video. Skip an unspecified handoff step.', 'vea-ops-handoff'),
            ('Make a video. Skip an unspecified extra step.', None),
            ('Make a video. Avoid the additional third-party step.', None),
            ('Buat video. Lewati penyuntingan.', 'vea-video-edit'),
            ('Audit UI. Naskah video jangan dibuat.', 'vea-video-script'),
            ('Periksa kode. Desain antarmuka tidak usah diubah.', 'vea-design-ui'),
            ('Prepare a teaching rubric. Keep sales discovery out of this.', 'vea-sales-discovery'),
            ('Check duplicate rows. Leave interface design for later.', 'vea-design-ui'),
            ('Review code. Set sales discovery aside.', 'vea-sales-discovery'),
            ('Audit UI. Save code review for later.', 'code-review'),
        ):
            with self.subTest(query=q):
                selected = vea.select(q, [], False, False)['selected_ids']
                if blocked:
                    self.assertNotIn(blocked, selected)
                    self.assertNotIn(blocked, engine.lookup(self.graph, q))
                else:
                    self.assertEqual(selected, [])
        self.assertEqual(vea.select('Review code. Keep SEO out of this.', [], False, False)['selected_ids'],
                         ['code-review'])

    def test_named_public_id_does_not_fall_back_to_a_recipe(self):
        for label, key in engine.index(self.graph).items():
            if key == 'memory':
                continue
            other = 'ui-audit' if key == 'code-review' else 'code-review'
            with self.subTest(name=label):
                q = label + ', skip ' + other
                expected = [] if label in engine.mode_aliases(self.graph[key]) else [key]
                self.assertEqual(vea.select(q, [], False, False)['selected_ids'], expected)
                self.assertEqual(vea.select(label + ', skip ' + key,
                                            [], False, False)['selected_ids'], [])
