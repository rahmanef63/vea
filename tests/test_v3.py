import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

import vea
import vea_engine as e
import vea_session as s
import vea_mcp as m


class V3(unittest.TestCase):
    def setUp(self):
        self.g=vea.graph()
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir=Path(tmp.name)
        self.cli=vea.ROOT/'vea.py'
        self.f=self.dir/'asset.txt'
        self.f.write_text('test')

    def runcli(self,*args,code=0,stdin='',seed=1):
        r=subprocess.run([sys.executable,str(self.cli),*args],cwd=self.dir,
                         capture_output=True,text=True,input=stdin,timeout=8,
                         env=dict(os.environ,PYTHONHASHSEED=str(seed)))
        self.assertEqual(r.returncode,code,r.stderr)
        return r.stdout

    def test_aliases(self):
        for k,v in self.g.items():
            for word in v['aliases']+[v['id']]:
                self.assertEqual(e.resolve(self.g,word),k)
            for rel in ('requires','precedes','repairs','validates','enhances','shares','conflicts','replaces'):
                self.assertLessEqual(set(v.get(rel,[])),self.g.keys())
        self.assertIn('vea-design-ui',self.runcli('load','--skill','vea-code-ui'))
        self.assertIn('code-review',self.runcli('code','review'))
        self.assertIn('vea-video-clip',self.runcli('video','clip'))
        self.assertEqual(e.lookup(self.g,'vea-code-ui'),['vea-design-ui'])
        self.assertEqual(e.lookup(self.g,'youtube shorts'),['vea-video-clip'])
        self.runcli('load','--skill','vea-memory',code=3)

    def test_repeat(self):
        for recipe in ('website','video','review','shorts','copy'):
            args=('plan','--recipe',recipe)
            a=self.runcli(*args,seed=1)
            b=self.runcli(*args,seed=782)
            self.assertEqual(a,b)
            p=json.loads(a)
            self.assertEqual(p,e.plan(dict(reversed(list(self.g.items()))),recipe))
            done=set()
            for group in p['stages']:
                self.assertLessEqual(len(group),4)
                for k in group:
                    self.assertLessEqual(set(p['dependencies'][k]),done)
                done.update(group)
            self.assertEqual(len(done),sum(map(len,p['stages'])))
        self.assertEqual(e.suggest('Create a 30 second product launch video'),'video')
        for task in ['jangan buat website','website video','bad guess']:
            with self.assertRaises(ValueError):
                e.suggest(task)

    def test_constraints(self):
        for args in [dict(skills=['vea-memory']),dict(skills=['memory'],allow_memory=True,deny_memory=True),
                     dict(recipe='website',budget=1),dict(recipe='video',exclude=['video-script']),
                     dict(skills=['code-animation','video-generate'])]:
            with self.assertRaises(ValueError):
                e.plan(self.g,**args)
        self.assertEqual(e.plan(self.g,skills=['vea-memory'],allow_memory=True)['stages'],[['memory']])
        self.runcli('plan','--recipe','website','--skill','memory','--allow-memory','without memory',code=2)
        p=e.plan(self.g,'video',exclude=['video-voice','code-animation'])
        self.assertIn('vea-video-generate',p['dependencies'])
        self.assertNotIn('vea-video-voice',p['dependencies'])
        self.assertIn('vea-code-animation',e.plan(self.g,'video')['dependencies'])
        full=e.plan(self.g,'website')
        tight=e.plan(self.g,'website',budget=full['estimated_tokens']-1)
        self.assertLess(tight['estimated_tokens'],full['estimated_tokens'])
        self.assertIn('vea-design-ui',tight['dependencies'])
        self.assertEqual(e.plan(self.g,'review',context=10000)['cap'],2000)

    def test_cycles(self):
        self.g['code-review']['requires']=['code-review']
        with self.assertRaises(ValueError):
            e.plan(self.g,'review')
        self.g['code-review']['requires']=[]
        self.g['code-review']['precedes']=['code-review']
        with self.assertRaises(ValueError):
            e.plan(self.g,'review')

    def test_checkpoints(self):
        plan=['plan','--recipe','review','--input-id','demo','--state']
        self.runcli(*plan,'a')
        self.runcli(*plan,'a',code=2)
        self.runcli('finish','--state','a',code=2)
        self.runcli('verify','code-review','--artifact',str(self.f),'--state','a')
        self.runcli('finish','--state','a')
        self.assertEqual(json.loads(self.runcli(*plan,'b','--reuse','a'))['reused'],['code-review'])
        self.assertEqual(json.loads(self.runcli(*plan,'c','--reuse','a','--model','unknown'))['reused'],[])
        self.assertEqual(json.loads(self.runcli('resume','--state','c'))['next'],['code-review'])
        self.assertNotIn('demo',(self.dir/'a').read_text())
        self.assertNotIn(str(self.f),(self.dir/'a').read_text())

    def test_repair(self):
        state=s.init(e.plan(self.g,'video'))
        while 'vea-video-audit' not in s.status(state)['next']:
            for k in s.status(state)['next']:
                s.verify(state,k,self.f,False,None)
        s.verify(state,'vea-video-audit',None,True,40)
        with self.assertRaises(ValueError):
            s.repair(state,'requirements',self.g)
        self.assertEqual(set(s.repair(state,'vea-video-caption',self.g)),
                         {'vea-video-audit','vea-video-ffmpeg','vea-video-caption'})
        self.assertIn('vea-code-animation',state['done'])
        for k in ['vea-video-caption','vea-video-ffmpeg']:
            s.verify(state,k,self.f,False,None)
        s.verify(state,'vea-video-audit',None,True,42)
        self.assertEqual(s.status(state)['status'],'blocked')
        with self.assertRaises(ValueError):
            s.repair(state,None,self.g)

    def test_retry_cap(self):
        state=s.init(e.plan(self.g,'review'))
        for n in (10,20,30):
            s.verify(state,'code-review',None,True,n)
            if n<30:
                s.repair(state,None,self.g)
        self.assertEqual(s.status(state)['status'],'blocked')

    def test_install(self):
        with zipfile.ZipFile(vea.ROOT/'vea.skill') as z:
            z.extractall(self.dir)
        self.cli=self.dir/'vea/scripts/vea_cli.py'
        self.assertEqual(json.loads(self.runcli('plan','--recipe','website')),e.plan(self.g,'website'))
        self.runcli('install','vea-code-ui','--to','client')
        self.runcli('update','vea-ui','--to','client')
        d=self.dir/'client/vea-design-ui'
        self.assertTrue((d/'NOTICE').exists())
        (d/'SKILL.md').write_text('mine')
        self.runcli('update','vea-ui','--to','client',code=2)
        self.assertEqual((d/'SKILL.md').read_text(),'mine')
        self.runcli('install','--pack','core','--to','client',code=2)

    def test_examples(self):
        from vea_cases import CASES
        self.assertEqual(set(CASES),set(e.RECIPES)-{'custom'})
        import shlex
        for key,case in CASES.items():
            self.assertEqual(case,json.loads(self.runcli('examples',key,'--json')))
            plan=json.loads(self.runcli(*shlex.split(case['command'])[1:]))
            self.assertEqual(plan,e.plan(self.g,key,**case.get('options',{})))
            self.assertEqual(case,m.call('vea_examples',{'recipe':key},self.g,None))
            self.assertNotIn('memory',plan['dependencies'])
        with zipfile.ZipFile(vea.ROOT/'vea.skill') as z:
            z.extractall(self.dir)
        self.cli=self.dir/'vea/scripts/vea_cli.py'
        self.assertEqual(json.loads(self.runcli('examples','--json')),CASES)

    def test_cross_field(self):
        self.assertEqual(e.suggest('Tolong buat modul ajar'),'lesson')
        self.assertIn('vea-data-funnel',e.lookup(self.g,'konversi'))
        p=e.plan(self.g,'analytics',skills=['education-lesson','education-assessment'])
        self.assertIn('vea-education-lesson',p['dependencies']['vea-education-assessment'])
        self.assertIn('vea-data-funnel',p['dependencies']['vea-data-chart'])
        self.assertEqual(e.plan(self.g,'review',skills=['vea-code-review'])['stages'],[['code-review']])

    def test_mcp(self):
        messages=[dict(jsonrpc='2.0',id=1,method='initialize',params={'protocolVersion':'2025-06-18'}),
                  dict(jsonrpc='2.0',method='notifications/initialized'),
                  dict(jsonrpc='2.0',id=2,method='tools/list')]
        for name,args in [('vea_plan',dict(recipe='video')),('vea_load',dict(skill='vea-memory')),
                          ('vea_plan',dict(skills=['memory'],allow_memory=True)),
                          ('vea_load',dict(skill='../x')),('vea_load',dict(skill='debugging'))]:
            messages.append(dict(jsonrpc='2.0',method='tools/call',id=3,params=dict(name=name,arguments=args)))
        out=self.runcli('mcp',stdin='\n'.join(map(json.dumps,messages)))
        rows=[json.loads(line)['result'] for line in out.splitlines()]
        self.assertEqual(rows[0]['protocolVersion'],'2025-06-18')
        self.assertEqual(len(rows[1]['tools']),5)
        self.assertEqual(json.loads(rows[2]['content'][0]['text']),e.plan(self.g,'video'))
        self.assertEqual([r['isError'] for r in rows[3:]],[True,True,True,False])
        self.assertEqual(m.handle('bad',self.g,None)['error']['code'],-32700)
