import itertools
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

import vea
import vea_engine as e
import vea_mcp as m
from vea_cases import CASES


class Workflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g=vea.graph()
        cls.assets=vea.catalog()

    def cli(self,*args,ok=True,script=None):
        r=subprocess.run([sys.executable,str(script or vea.ROOT/'vea.py'),*args],
                         text=True,capture_output=True,timeout=10)
        self.assertEqual(r.returncode,0 if ok else 2,r.stderr)
        return r.stdout if ok else r.stderr

    def call(self,**args):
        return m.call('execute',args,self.g,lambda k:vea.read_verified(self.assets[k]),True)

    def test_discovery(self):
        self.assertEqual({e.resolve(self.g,k) for k in e.ranker.CUES},self.g.keys()-{'memory'})
        for k,v in e.ranker.CUES.items():
            for phrase in v.split('|'):
                self.assertEqual(e.ranker.intents(self.g,phrase),[e.resolve(self.g,k)],phrase)
        for query in ['ikon abstrak','wanita','qwerty','jangan edit video','no captions']:
            self.assertEqual(e.ranker.intents(self.g,query),[])
        r=e.ranker.rank(self.g,'tolong cek kualitas data csv')
        self.assertEqual(r,e.ranker.rank(dict(reversed(list(self.g.items()))),'tolong cek kualitas data csv'))
        self.assertEqual(r[0]['skill'],'vea-data-quality')
        self.assertEqual(e.ranker.intents(self.g,'subtitle ffmpeg'),[])
        self.assertEqual(e.lookup(self.g,'vea-code-ui'),['vea-design-ui'])

    def test_constraints(self):
        for name in CASES:
            with self.subTest(name=name):
                core=e.plan(self.g,name,profile='core')
                full=e.plan(self.g,name,profile='full')
                mid=e.plan(self.g,name)
                self.assertLessEqual(core['dependencies'].keys(),mid['dependencies'].keys())
                self.assertLessEqual(core['dependencies'].keys(),full['dependencies'].keys())
                self.assertEqual(mid['minimum_tokens'],core['minimum_tokens'])
                u=mid['utility']
                self.assertEqual(u['score'],u['fit']+u['bonus']-u['risk']-u['units']-u['pairs']-len(mid['stages']))
                with self.assertRaisesRegex(ValueError,'Need at least'):
                    e.plan(self.g,name,budget=mid['minimum_tokens']-1)
                self.assertEqual(self.call(recipe=name,profile='core',stage=0)['plan_id'],core['plan_id'])

    def test_packets_against_all_partitions(self):
        # All boundaries for small sequences, including zero-cost cached stages.
        for sizes in itertools.product([0,1,3],repeat=5):
            costs=dict(enumerate(sizes))
            stages=[[k] for k in costs]
            for limit in (3,5):
                plans=[]
                for bits in range(16):
                    ends=[i+1 for i in range(4) if bits>>i&1]+[5]
                    peak=max(sum(sizes[i:j]) for i,j in zip([0]+ends,ends))
                    if peak<=limit:
                        plans.append((len(ends),peak,-ends[0]))
                self.assertEqual(e.packet(stages,costs,1,limit),-min(plans)[2])

    def test_read_once(self):
        for key in CASES:
            args=dict(recipe=key,example=True)
            p=self.call(**args,stage=0)
            ids=[k for group in p['stages'] for k in group]
            cold=self.call(**args,window=50000)
            self.assertEqual(list(cold['instructions']),ids)
            self.assertIsNone(cold['next_stage'])
            warm=m.call('execute',dict(**args,known=[self.g[k]['sha256'] for k in ids],window=1),
                        self.g,lambda k:self.fail('cached body read'),True)
            self.assertEqual(warm['instructions'],{})
            self.assertEqual(warm['packet_tokens'],0)
            self.assertEqual(list(warm['cached']),ids)
            self.assertEqual(warm['plan_id'],p['plan_id'])
        first=self.call(recipe='website',window=2000,known=['0'*64])
        self.assertIn('requirements',first['instructions'])
        self.assertEqual(first['order'],first['stages'][:first['next_stage']-1])
        for extra in [dict(window=1),dict(known=['x']),dict(known=[False]),dict(window=False),
                      dict(known=['0'*64]*49),dict(checks_only=True,stage=0),dict(profile='loud'),
                      dict(checks_only=True,skills=['vea-memory']),dict(checks_only=True,window=50)]:
            with self.assertRaises(ValueError):
                self.call(recipe='website',**extra)

    def test_results(self):
        for k in self.g.keys()-{'memory'}:
            checks=self.call(skills=[k],checks_only=True)
            self.assertNotIn('instructions',checks)
            self.assertTrue(all(len(row['check'])>30 for row in checks['checks'].values()))
        self.cli('check','memory',ok=False)

    def test_start(self):
        p=json.loads(self.cli('start','Buat video tanpa suara dengan storytelling dan subtitle','--json'))
        self.assertFalse({'vea-audio-sfx','vea-video-voice'}&p['dependencies'].keys())
        self.assertIn('vea-video-caption',p['dependencies'])
        self.assertEqual(json.loads(self.cli('start','website','--json')),e.plan(self.g,'website'))
        self.assertEqual(json.loads(self.cli('start','website','--stage','1','--window','2000')),
                         self.call(recipe='website',window=2000))
        self.assertIn('copy ·',self.cli('start','buat copywriting untuk website'))
        self.assertIn('vea-growth-seo',self.cli('start','website dengan SEO','--profile','core','--json'))
        for task in ('website dan video','jangan gunakan seo','memory','unclear','tanpa memori'):
            self.cli('start',task,ok=False)

    def test_archive_state(self):
        with tempfile.TemporaryDirectory() as folder:
            with ZipFile(vea.ROOT/'vea.skill') as z:
                z.extractall(folder)
            script=Path(folder)/'vea/scripts/vea_cli.py'
            job=str(Path(folder)/'job.json')
            self.cli('start','analytics','--state',job,script=script)
            r=json.loads(self.cli('next','--state',job,'--load',script=script))
            self.assertEqual([x['skill_id'] for x in r['skills']],r['next'])
            self.cli('next','--state',job,'--load','--model','different',ok=False,script=script)
            self.cli('start','--skill','memory','--allow-memory','--state',job+'m',script=script)
            self.cli('next','--state',job+'m','--load',ok=False,script=script)

    def test_local_formats(self):
        with tempfile.TemporaryDirectory() as folder:
            for fmt,valid,bad in [
                ('html','<!doctype html><html><title>A</title></html>','<html>'),
                ('srt','1\n00:00:00,000 --> 00:00:00,500\nHello','1\n00:00:01,000 --> 00:00:00,500\nHello'),
                ('json','{"v":0}','{"v":1,"v":2}')]:
                f=Path(folder)/('test.'+fmt)
                f.write_text(valid)
                self.assertTrue(json.loads(self.cli('validate',str(f)))['passed'])
                for invalid in [bad,'~~~\n'+valid+'\n~~~']:
                    f.write_text(invalid)
                    self.cli('validate',str(f),ok=False)

    def test_format_profiles(self):
        for key in ['1017','1214']:
            model='ollama-cloud/deepseek-v4.1-flash:'+key
            row=vea.materialize(['vea-code-frontend'],model,[])[0]
            self.assertEqual('raw-file.md' in [item['name'] for item in row['loaded_references']],key=='1214')
            self.assertGreater(e.plan(self.g,'website',model=model)['estimated_tokens'],
                               e.plan(self.g,'website')['estimated_tokens'])
