import json
import subprocess
import sys
import unittest
import vea
import vea_cases
import vea_mcp as m


class Compact(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph=vea.graph()
        cls.catalog=vea.catalog()

    def run_tool(self,name,**args):
        return m.call(name,args,self.graph,lambda k:vea.read_verified(self.catalog[k]),True)

    def test_every_stage(self):
        for key,case in vea_cases.CASES.items():
            plan=m.call('vea_plan',dict(recipe=key,**case.get('options',{})),self.graph,None)
            args=dict(recipe=key,example=True)
            preview=self.run_tool('execute',stage=0,**args)
            self.assertNotIn('instructions',preview)
            self.assertEqual(preview['stages'],plan['stages'])
            for n,stage in enumerate(plan['stages'],1):
                r=self.run_tool('execute',stage=n,**args)
                self.assertEqual(r['plan_id'],plan['plan_id'])
                self.assertEqual('stages' in r,n==1)
                self.assertEqual(r['next_stage'],n+1 if n<len(plan['stages']) else None)
                self.assertEqual(r['instructions'],{k:vea.read_verified(self.catalog[k]) for k in stage})
                args['plan_id']=r['plan_id']

    def test_reject_before_load(self):
        for args in ({},{'skills':['memory']},{'skills':['vea-memory']},{'code':'x'},
                     {'url':'https://example.invalid'},{'path':'README.md'},{'stage':True},
                     {'stage':100},{'plan_id':'stale'},{'allow_memory':True},{'stage':-1},
                     {'skills':['bad']},{'budget':0},{'skills':['x']*33},{'example':'true'}):
            with self.subTest(args=args),self.assertRaises(ValueError):
                m.call('execute',dict({'recipe':'review'} if args else {},**args),
                       self.graph,lambda k:self.fail('unexpected load'),True)

    def test_paging(self):
        offset=0
        ids=[]
        while offset is not None:
            page=self.run_tool('search',offset=offset)
            self.assertLessEqual(len(page['skills']),8)
            ids.extend(page['skills'])
            offset=page['next_offset']
        self.assertEqual(ids,sorted(self.graph.keys()-{'memory'}))
        self.assertEqual(list(self.run_tool('search',query='vea-code-ui')['skills']),['vea-design-ui'])

    def test_ptc(self):
        cli=[sys.executable,str(vea.ROOT/'vea.py')]
        definitions=json.loads(subprocess.check_output(cli+['ptc']))
        self.assertEqual([d['name'] for d in definitions],['search','execute'])
        for d in definitions:
            self.assertEqual(d['allowed_callers'],['code_execution_20260120'])
        args={'name':'execute','input':{'recipe':'review'}}
        result=json.loads(subprocess.check_output(cli+['dispatch'],input=json.dumps(args).encode()))
        self.assertEqual(result,self.run_tool('execute',recipe='review'))

    def test_source_coverage(self):
        read=lambda name:json.loads((vea.ROOT/'registry'/name).read_text())
        rows={s['id']:s for s in read('sources.json')['sources']}
        decisions=read('adaptations.json')
        self.assertEqual(decisions.keys(),self.graph.keys())
        for k,r in decisions.items():
            self.assertTrue(r['sources'])
            for sid in r['sources']:
                src=rows[sid]
                self.assertEqual(src['rights_status'],'permitted_adapt')
                self.assertIn(k,src['fields'])
                self.assertRegex(src['review_revision'],r'^[a-f0-9]{40}$')
                self.assertTrue(src['audited_files'])
                for path,digest in src['audited_files'].items():
                    self.assertIn(path,src['monitored_paths'])
                    self.assertRegex(digest,r'^[a-f0-9]{64}$')

    def test_exact_model_guard(self):
        import vea_engine as e
        key='ollama-cloud/deepseek-v4.1-flash:1017'
        self.assertEqual(vea.materialize([],key,[]),[])
        ids=['vea-video-caption','vea-data-chart']
        for model,n in [(key,1),(key+'x',0),('',0)]:
            rows=vea.materialize(ids,model,[])
            guards=[x for row in rows for x in row['loaded_references'] if x['name']=='batch-check']
            self.assertEqual(len(guards),n)
        p=e.plan(self.graph,skills=ids,model=key)
        self.assertEqual(p['estimated_tokens'],sum(self.graph[k]['cost'] for k in p['dependencies'])+
                         (len(e.BATCH_GUIDANCE[key].encode())+2)//3)
