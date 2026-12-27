import unittest,tempfile,json,os,subprocess,sys,sqlite3
from unittest.mock import patch
from pathlib import Path
import main as m,api,with_table as w,transpose as tr,mask_rows
import model_port as mp
from test_main import Q,example
from test_transport import loopback

class Delivery(unittest.TestCase):
    def test_source_boundaries(self):
        r=example()
        for source in ('third_party_compatible','official','local_server'):
            z=[{**x,'source':source,'model_returned':x['snapshot'],'model_requested':'selector','endpoint_ref':'fixed'}for x in r]
            self.assertEqual(m.summary(z,Q)['source'],source)
            for k,v in [('source','unknown'),('source','fixture'),('model_returned','x'),('endpoint_ref','B'),('model_body','wrong')]:
                with self.assertRaises(ValueError):m.validate([{**z[0],k:v},*z[1:]],Q)
        with self.assertRaises(ValueError):m.validate([],Q)
    def test_local_server_and_resume(self):
        with tempfile.TemporaryDirectory()as f,loopback()as(root,calls):
            p=Path(f);cache=p/'cost.sqlite3';log=p/'api.jsonl'
            env={'PATH':os.environ.get('PATH',''),'PYTHONDONTWRITEBYTECODE':'1','BASE_URL':root,'MODEL':'demo','API_KEY':'CLOUD_TEST_ONLY'}
            cmd=[sys.executable,str(m.BASE/'api.py')]
            self.assertEqual(162,json.loads(subprocess.check_output(cmd,env=env))['planned'])
            run=cmd+['--out',str(log),'--cache',str(cache),'--max-calls','1','--live','--local-free','--max-budget','0','--token-field','max_tokens']
            subprocess.check_output(run,env=env)
            self.assertIsNone(calls[0][2]);self.assertEqual(len(calls),1)
            self.assertIn('max_tokens',calls[0][3]);self.assertNotIn('meta',calls[0][3])
            again=p/'new-journal.jsonl'
            run[run.index(str(log))]=str(again)
            subprocess.check_output(run,env=env)
            self.assertTrue(json.loads(again.read_text())['cache_hit'])
            target=p/'converted'
            subprocess.check_output(cmd+['--new',str(again),'--export',str(target)],env=env)
            result=m.summary(m.iter_records(target),Q)
            self.assertEqual(len(calls),1)
            self.assertEqual(result['source'],'local_server')
            self.assertEqual(result['records'][0]['snapshot'],'demo-2026')
            self.assertEqual(result['reports']['native']['decision'],'incomplete')
    def test_replay_and_shift(self):
        z=w.evaluate(m.BASE/'evidence/table.jsonl',Q)
        self.assertEqual(len(z['records']),162)
        self.assertEqual({k:v['passed']for k,v in z['counts'].items()},
         {'main-direct':3,'main-worksheet':5,'main-query':5,'holdout-direct':3,'holdout-query':0,'holdout-worksheet':5})
        r=tr.compare(z)
        self.assertEqual((r['queries'],r['both']),(5,3))
        self.assertEqual([x['id']for x in r['tests'] if not x['remained']],['D08','D08'])
        for q in Q.values():
            self.assertEqual(len(set(m.compact(t['answer'])for t in (q,tr.edit(q,False),tr.edit(q,True)))),3)
    def test_followup(self):
        data=mask_rows.score(m.BASE/'evidence/shape.jsonl')
        self.assertEqual([data['counts'][k]['reusable']for k in ('main-sample','main-types','holdout-sample','holdout-types')],[3,3,6,2])
        b=mask_rows.jobs()
        for j in b:
            if j['meta']['arm']=='types':self.assertNotIn('原表',j['messages'][1]['content'])
    def test_totals_and_types(self):
        r=Q['D08'];query='SELECT 代号, 单价分*40+运费分 AS 分 FROM t WHERE 天数<=5 ORDER BY 分 ASC LIMIT 1'
        self.assertEqual(w.compute(r,query),['V2',500])
        for q in [tr.edit(r,True),tr.edit(r,False)]:self.assertEqual(w.compute(q,query),q['answer'])
        for query in ['','select * from t','pragma table_info(t)','select * from sqlite_schema','select * from t;select 1','update t set 天数=9']:
            with self.assertRaises((ValueError,sqlite3.Error)):w.compute(r,query)
    def test_different_failures(self):
        r=example()
        for x in r:
            idx=int(x['task_id'][1:])
            x['elapsed_ms']=100 if x['arm']=='full'else 5
            x['response']=m.compact({'answer':Q[x['task_id']]['answer']if idx!=2 or x['arm']=='bare'else []})
        report=m.summary(r,Q)['reports']['native'];pair=report['main']['paired']
        self.assertEqual(pair[0]['new']['gain'],0)
        self.assertEqual(pair[1]['new']['lost'],3)
        self.assertGreater(report['main']['cells']['new_full']['elapsed_ms'],report['main']['cells']['new_bare']['elapsed_ms'])
        self.assertGreater(report['main']['cells']['new_full']['attempts'],0)
if __name__=='__main__':unittest.main()
