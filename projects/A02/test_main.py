import copy,json,tempfile,unittest,sys,subprocess,math
from pathlib import Path
import main as m

def reference(q):
    i=q['id'];r=q['rows']
    if i=='D01':
        final={}
        for k,n,s in sorted(r,key=lambda z:z[1]):final[k]=s
        return sorted(k for k,v in final.items()if v=='待取')
    if i=='D02':return ['南厅' if (a,b,c)==('周三','下午','北厅') else c for a,b,c in r]
    if i=='D03':return [sum(n-v for a,b,n,v in r if a==k and b=='已交接')for k in '青白']
    if i=='D04':return [sum(c-b-d for a,b,c,d,s in r if a==k and s=='计费')for k in '甲乙']
    if i=='D05':
        z={}
        for a,b,c,d in r:z.setdefault(b,(a,d if c=='收入'else -d))
        return [sum(v for x,v in z.values()if x==k)for k in '甲乙']
    if i=='D06':return [a for a,b,c,d in r if d=='普通' and c>=dict(外=100,内=60)[b]]
    if i=='D07':
        s=set()
        for a,b,c in r:(s.add if c=='报名' else s.discard)((a,b))
        return [sum(b==k for a,b in s)for k in (1,2)]
    if i=='D08':return list(min((40*b+c,a) for a,b,c,d in r if d<=5)[::-1])
    if i=='D09':return [b.removesuffix('.bak')if a=='文件'else b for a,b in r]
    if i=='D10':return [sum(min(b,c) for a,b,c,d in r if a==k and d=='有票')for k in '甲乙']
    if i=='D11':return [a for a,b,c in r if b>='12:30' or c<='12:00']
    if i=='D12':return [math.ceil(sum(b for a,b,c in r if a==k and c=='合格')/6)for k in '蓝红']
    if i=='H01':return sorted(x for x,v in dict(r).items()if v=='借出')
    if i=='H02':return [v+2 if k=='正文' and v>=3 else v for k,v in r]
    if i=='H03':return [a for a,b,c in r if b=='A' and (c=='未回复'or c>30)]
    if i=='H04':return [sum(n*(12 if u=='包'else 1) for a,n,u,b in r if b=='有效' and a==k)for k in '甲乙']
    if i=='H05':
        def minute(t):return int(t[:2])*60+int(t[3:])
        return [(minute(b)-minute(a))%(24*60) for a,b in r]
    if i=='H06':return [sum(c for a,b,c,d in r if b=='退款' and d=='批准' and a==k)for k in '甲乙']
    raise KeyError(i)

Q=m.tasks(m.BASE/'tasks.json')
def example():
    cut={'oldbare':4,'oldfull':10,'newbare':9,'newfull':10}
    out=[]
    for z in m.plan(Q,{'bare':'','full':'skill'},{'old':'one','new':'two'},['native'],m.DEFAULT_SEEDS):
        ok=int(z['task_id'][1:])<=cut[z['version']+z['arm']]
        out.append(dict(z,source='fixture',status='ok',elapsed_ms=14,fee_micros=3,currency='CNY',response=m.compact({'answer':Q[z['task_id']]['answer']if ok else []})))
    return out
class TestStudy(unittest.TestCase):
    def test_freeze_and_oracle(self):
        self.assertEqual(len(Q),18);m.verify()
        for i in Q:self.assertEqual(reference(Q[i]),Q[i]['answer'],i)
    def test_score_is_strict(self):
        for bad in ['{"answer":[true]}','{"answer":[1.0]}','{"answer":[1], "answer":[1]}','{"answer":[1],"meta":"x"}','Here is 1','{"answer":["1"]}','{"answer":[NaN]}','[]','{"answer":[1,2]}']:
            self.assertNotEqual(m.grade(bad,[1]),'pass',bad)
        self.assertEqual(m.grade(' { "answer":[1] } ',[1]),'pass')
    def test_paired(self):
        r=example();s=m.summary(r+[r[0]],Q)
        self.assertEqual(s['duplicates'],1);d=s['reports']['native']['main']
        self.assertAlmostEqual(d['delta']['value'],-5/12)
        self.assertEqual([d['cells'][k]['passed']for k in ('old_bare','old_full','new_bare','new_full')],[12,30,27,30])
        self.assertEqual(d['delta']['tasks'],12)
    def test_partial(self):
        s=m.summary([r for r in example()if r['version']=='new'],Q)['reports']['native']
        self.assertIsNone(s['main']['delta']);self.assertEqual(s['decision'],'incomplete')
    def test_timeout_cost(self):
        g=example();g[0]['status']='timeout';g[0]['fee_micros']=500
        z=m.summary(g,Q);self.assertEqual(z['records'][0]['reason'],'timeout')
        self.assertEqual(sum(r['fee_micros']for r in z['records']),500+3*(len(g)-1))
    def test_bad_import(self):
        r=example()
        for k,v in [('elapsed_ms',-1),('run_id',''),('seed',True),('arm','pro'),('snapshot','bad'),('status','ok2'),('case_hash','x')]:
            with self.assertRaises(ValueError):m.validate([{**r[0],k:v}]+r[1:],Q)
        with self.assertRaises(ValueError):m.validate(r+[{**r[0],'run_id':'new'}],Q)
        with self.assertRaises(ValueError):m.validate(r+[{**r[0],'response':'bad'}],Q)
    def test_order_and_pairing(self):
        r=example();s=m.summary(r,Q)['reports']
        self.assertEqual(s,m.summary(r[::-1],Q)['reports'])
        r[0]['seed']+=2
        self.assertEqual(m.summary(r,Q)['reports']['native']['decision'],'incomplete')
    def test_custom(self):
        with tempfile.TemporaryDirectory()as t:
            a=Path(t)/'a.json';a.write_text(m.compact([Q['D01'],Q['D01']]),encoding='utf8')
            with self.assertRaises(ValueError):m.tasks(a)
            a.write_text(m.compact([Q['H02']]),encoding='utf8')
            self.assertEqual(len(m.tasks(a)),1)
    def test_resume_no_change(self):
        with tempfile.TemporaryDirectory()as tmp:
            path=Path(tmp)/'f.jsonl'
            cmd=[sys.executable,str(m.BASE/'main.py')]
            subprocess.check_output(cmd+['fixture','--records',str(path)])
            before=m.sha(path)
            out=m.parse(subprocess.check_output(cmd+['plan','--records',str(path)]).decode())
            self.assertEqual(out['left'],0);self.assertEqual(before,m.sha(path))
            q=subprocess.run(cmd+['fixture','--records',str(path)],capture_output=True)
            self.assertTrue(q.returncode);self.assertEqual(before,m.sha(path))
    def test_published_data(self):
        store=m.BASE/'evidence/runs.jsonl'
        if not store.exists():self.skipTest("No local benchmark file")
        r,d=m.validate(m.iter_records(store),Q)
        self.assertEqual((len(r),d),(648,0))
        inputs={}
        for row in r:
            self.assertEqual(row['engine'],'mlx')
            if row['template']=='shared':
                key=row['task_id'],row['arm']
                self.assertEqual(inputs.setdefault(key,row['ids_hash']),row['ids_hash'])
if __name__=='__main__':unittest.main()
