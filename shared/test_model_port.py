import unittest as t, tempfile, time, os, sqlite3, concurrent.futures as ft
from pathlib import Path
from unittest.mock import patch
import model_port as mp
msg=[dict(role='user',content='Write a single number.')]
SYNTHETIC=''.join(['T','E','S','T','_','O','N','L','Y','_','9'])
def respond(dest,payload,auth,timeout):
    return {'model':'m-202601','choices':[{'finish_reason':'stop','message':{'content':'17'}}],'usage':{'prompt_tokens':8,'completion_tokens':1}},'m-202601'
class AdapterTests(t.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'replies.db'
        p=patch.dict(os.environ,{'API_KEY':SYNTHETIC});p.start();self.addCleanup(p.stop)
    def client(self,**params):
        return mp.Port(**dict(dict(base_url='https://gateway.example/v1/',model='demo',cache=self.path,max_budget='0.02',
                                   max_call_cost='0.01',send=respond,live=True),**params))
    def test_usage_null_zero_and_conflict(self):
        self.assertIsNone(mp.accounting({})['cached_tokens'])
        u=mp.accounting({'usage':{'prompt_tokens_details':{'cached_tokens':0},
                                 'cache_creation_input_tokens':4},
                         'usageMetadata':{'thoughtsTokenCount':25}})
        self.assertEqual((u['cached_tokens'],u['reasoning_tokens'],u['cache_write_tokens']),(0,25,4))
        u=mp.accounting({'usage':{'cached_tokens':14,'prompt_cache_hit_tokens':9}})
        self.assertIsNone(u['cached_tokens'])
        self.assertEqual(u['cached_tokens_source'],'conflict')
        for bad in (True,-1,2.7,'3'):
            with self.assertRaises(mp.ConfigError):mp.accounting({'usage':{'cached_tokens':bad}})

    def test_truncation_keeps_the_attempt(self):
        result=mp.normalize({'model':'test','choices':[{'finish_reason':'length',
                             'message':{'content':None}}]},None)
        self.assertEqual((result['status'],result['response']),('limit',''))

    def test_native_instead_of_text(self):
        payload={'choices':[{'finish_reason':'tool_calls',
                  'message':{'content':None,'tool_calls':[{'name':'never_store_this'}]}}]}
        r=mp.normalize(payload,None)
        self.assertEqual((r['finish_reason'],r['native_call'],r['status']),('tool_calls',True,'other'))
        self.assertNotIn('never_store_this',mp.pack(r))

    def test_disabled(self):
        with self.assertRaises(mp.BudgetStop):self.client(max_budget='0').chat(msg)
        with self.assertRaises(mp.BudgetStop):self.client(max_call_cost='0').chat(msg)
        with self.assertRaises(mp.Offline):self.client(live=False).chat(msg)
        self.assertEqual(self.client().balance()['calls'],0)
    def test_durable(self):
        calls=[]
        def record(*a):calls.append(True);return respond(*a)
        x=self.client(send=record).chat(msg)
        self.assertEqual((x['source'],x['model_requested'],x['model_returned'],x['fee_micros']),('third_party_compatible','demo','m-202601',None))
        with patch.dict(os.environ,{'API_KEY':''}):
            z=self.client(max_budget='0',send=record,live=False).chat(msg)
            self.assertTrue(z['cache_hit']);self.assertEqual(z['new_reservation_micros'],0)
        self.assertEqual(len(calls),1)
        db=self.path.read_bytes()
        self.assertFalse(SYNTHETIC.encode() in db or msg[0]['content'].encode() in db)
        if os.name=='posix':self.assertEqual(0,self.path.stat().st_mode&0o077)
    def test_currency_and_endpoints(self):
        a=self.client().chat(msg)
        with self.assertRaises(mp.ConfigError):self.client(currency='CNY').chat(msg)
        b=self.client(base_url='https://api.openai.com/v1').chat(msg)
        self.assertEqual('official',b['source']);self.assertNotEqual(a['request_ref'],b['request_ref'])
        self.assertEqual(self.client(base_url='https://api.openai.com.example').dst[3],'third_party_compatible')
        self.assertEqual(self.client(base_url='https://api.openai.com:81/v1').dst[3],'third_party_compatible')
        for url in ['http://api.openai.com','https://test.com/a?token=x','https://demo@host.example','https://host#x','https://demo.tld/../v1']:
            with self.assertRaises(mp.ConfigError):self.client(base_url=url)
    def test_distinct(self):
        self.client().chat(msg,trial='run1');self.client().chat(msg,trial='run2')
        with self.assertRaises(mp.BudgetStop):self.client(model='changed').chat(msg)
        with self.assertRaises(mp.BudgetStop):self.client().chat(msg,trial='run1',max_tokens=8)
    def test_mismatched_cached_response_never_rebilled(self):
        calls=[]
        def count(*args):calls.append(1);return respond(*args)
        client=self.client(max_budget='1',send=count)
        a=client.chat(msg,trial='A')
        b=client.chat(msg,trial='B')
        with mp.closing(mp.safe_db(self.path)) as db:
            db.execute('UPDATE calls_v1 SET result=(SELECT result FROM calls_v1 WHERE id=?) WHERE id=?',
                       (a['request_ref'],b['request_ref']))
            db.execute('UPDATE calls_v1 SET ceiling=0 WHERE id=?',(a['request_ref'],))
        for label in ('A','B'):
            with self.assertRaisesRegex(mp.ConfigError,'reservation'):client.chat(msg,trial=label)
        self.assertEqual(len(calls),2)
    def test_pending(self):
        called=[]
        def timeout(*a):called.append(1);raise TimeoutError(SYNTHETIC)
        for _ in range(2):
            with self.assertRaises(mp.Pending) as ex:self.client(send=timeout).chat(msg)
            self.assertNotIn(SYNTHETIC,str(ex.exception))
        self.assertEqual(1,len(called))
        self.assertEqual(self.client().balance()['unresolved'],1)
        with self.assertRaises(mp.BudgetStop):self.client(max_budget='0.01').chat(msg,trial='s2')
    def test_reflection(self):
        def abuse(*args):
            b,h=respond(*args);b['choices'][0]['message']['content']=SYNTHETIC
            return b,h
        with self.assertRaises(mp.Pending):self.client(send=abuse).chat(msg)
        self.assertNotIn(SYNTHETIC.encode(),self.path.read_bytes())
    def test_missing_or_conflicting(self):
        b,h=respond(None,None,None,2)
        self.assertEqual(mp.normalize(b,'other')['identity_status'],'conflict')
        del b['model']
        self.assertEqual(mp.normalize(b,'x-model')['model_returned'],'x-model')
        self.assertEqual(mp.normalize(b,None)['identity_status'],'missing')
    def test_race(self):
        def one(i):
            try:return self.client(max_budget='0.01').chat(msg,trial=str(i))
            except mp.BudgetStop:return None
        with ft.ThreadPoolExecutor(6) as p:
            self.assertEqual(sum(bool(r)for r in p.map(one,range(12))),1)
        self.assertEqual(self.client().balance()['used_ceiling_micros'],10000)
    def test_one_attempt(self):
        calls=[]
        def slow(*a):calls.append(True);time.sleep(.05);return respond(*a)
        def one(_):
            try:return self.client(send=slow).chat(msg)['response']
            except mp.Pending:return 'pending'
        with ft.ThreadPoolExecutor(8) as p:out=list(p.map(one,range(20)))
        self.assertEqual(len(calls),1);self.assertIn('17',out)
    def test_money(self):
        self.assertEqual(mp.money('0.000001'),1)
        for x in ['NaN','-1','0.0000001','1e-9','1.0x','']:
            with self.assertRaises(ValueError):mp.money(x)
    def test_no_auth(self):
        with patch.dict(os.environ,{'API_KEY':''}):
            with self.assertRaises(mp.ConfigError):self.client().chat(msg)
        self.assertEqual(self.client().balance()['calls'],0)
if __name__=='__main__':t.main()
