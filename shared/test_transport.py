"""Live loopback I/O only. No provider credentials, Internet, or proxy settings required."""
import argparse,json,tempfile,unittest,os,http.server,threading,ssl,shutil,subprocess
from pathlib import Path
from unittest.mock import patch
from contextlib import contextmanager
import model_port as mp

QUERY=[dict(role='user',content='What is 3 + 4?')]
REPLY={'model':'demo-2026','choices':[{'finish_reason':'stop','message':{'content':'7'}}]}
DUMMY=''.join(('DEMO','-FAKE','-SECRET','-TEST'))
@contextmanager
def loopback(tls=None,redirect=False,body=None):
    observed=[]
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def do_CONNECT(self):
            observed.append((self.command,self.path,self.headers.get('Authorization')))
            self.send_response(200);self.end_headers();self.wfile.flush()
            sock=tls.wrap_socket(self.connection,server_side=True)
            with sock:Handler(sock,self.client_address,self.server)
            self.close_connection=True
        def do_POST(self):
            observed.append((self.command,self.path,self.headers.get('Authorization'),json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
            self.send_response(307 if redirect else 200)
            if redirect:self.send_header('Location','http://127.0.0.1:1/do-not-replay')
            self.send_header('Content-Type','application/json')
            self.send_header('X-Model-Id','demo-2026');self.end_headers()
            self.wfile.write(body if body is not None else mp.pack(REPLY).encode())
    class Quiet(http.server.HTTPServer):
        def handle_error(self,*a):pass
    with Quiet(('127.0.0.1',0),Handler) as httpd:
        thread=threading.Thread(target=httpd.serve_forever,args=(.01,),daemon=True);thread.start()
        try:yield 'http://127.0.0.1:'+str(httpd.server_port),observed
        finally:httpd.shutdown();thread.join(3)

class TransportTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.tmp=Path(t.name)
        env=patch.dict(os.environ,{'API_KEY':DUMMY,'LOCAL_API_KEY':'','HTTPS_PROXY':'unsupported://bad.proxy'})
        env.start();self.addCleanup(env.stop)
    def client(self,url,**kw):
        return mp.Port(base_url=url,model='demo',cache=self.tmp/'responses.db',live=True,**kw)
    def test_source_table(self):
        self.assertEqual(mp.target('https://api.deepseek.com'),('api.deepseek.com',443,'/chat/completions','official'))
        for url in ['https://api.openai.com/v1','https://api.deepseek.com/v1/','https://api.deepseek.com/chat/completions',
                    'https://generativelanguage.googleapis.com/v1beta/openai/']:
            self.assertEqual(mp.target(url)[3],'official')
        for url in ['https://generativelanguage.googleapis.com/v1','https://api.deepseek.com/anthropic','https://api.deepseek.com:8443','https://api.openai.com.example/v1','https://api.openai.com/chat/completions']:
            self.assertEqual(mp.target(url)[3],'third_party_compatible')
        for url in ['http://localhost:11434/v1','http://127.0.0.1:8000','http://[::1]:8081/v1']:
            self.assertEqual(mp.target(url)[3],'local_server')
        for url in ['http://example.com/v1','http://127.1','http://localhost.test','http://2130706433','http://0.0.0.0','http://127.0.0.1.','http://localhost@remote.test','http://127.0.0.1:99999','https://user:pass@test.invalid','http://[::1]x:8000','http://localhost:8080/v1?secret=1']:
            with self.assertRaises(mp.ConfigError):mp.target(url)
    def test_loopback(self):
        with loopback()as (root,trace):
            with self.assertRaises(mp.BudgetStop):self.client(root).chat(QUERY)
            result=self.client(root.replace('127.0.0.1','localhost'),local_free=True,proxy_env=True).chat(QUERY)
            self.assertEqual(trace[0][:3],('POST','/v1/chat/completions',None))
            self.assertEqual((result['source'],result['fee_micros'],result['identity_status']),('local_server',0,'reported'))
            self.assertTrue(self.client(root).chat(QUERY)['cache_hit'])
            with patch.dict(os.environ,{'LOCAL_API_KEY':'local-only-001'}):
                self.client(root,local_free=True).chat(QUERY,trial='local-key')
            self.assertEqual(len(trace),2);self.assertEqual(trace[1][2],'Bearer local-only-001')
            self.assertNotIn(DUMMY,str(trace))
            self.assertNotIn(b'local-only-001',(self.tmp/'responses.db').read_bytes())
    def test_redirection_never_retries(self):
        with loopback(redirect=True)as(root,trace):
            for _ in range(2):
                with self.assertRaises(mp.Pending):self.client(root,local_free=True).chat(QUERY)
            self.assertEqual(len(trace),1)
    def test_duplicate_response_field_retains_reservation(self):
        raw=b'{"model":"other",'+mp.pack(REPLY).encode()[1:]
        with loopback(body=raw)as(root,trace):
            client=self.client(root,max_budget='1',max_call_cost='0.01')
            for _ in range(2):
                with self.assertRaises(mp.Pending):client.chat(QUERY)
            self.assertEqual(len(trace),1)
            self.assertEqual(client.balance()['unresolved'],1)
            self.assertEqual(client.balance()['used_ceiling_micros'],10000)
    def test_bad_proxies(self):
        with self.assertRaises(mp.ConfigError):self.client('http://localhost:8000',proxy='http://localhost:4888')
        with self.assertRaises(mp.ConfigError):self.client('https://remote.test',local_free=True)
        with self.assertRaises(mp.ConfigError):self.client('https://remote.test',proxy_env=True)
        self.assertIsNone(self.client('https://remote.test').proxy)
        for s in ['','http://user@localhost:8080','http://localhost:8080/x','socks5://localhost','https://localhost:8080']:
            with self.assertRaises(mp.ConfigError):mp.proxy_target(s)
    def test_legacy_cache_not_rebilled(self):
        local=self.client('https://api.deepseek.com',max_budget='1',max_call_cost='1')
        old=('api.deepseek.com',443,'/v1/chat/completions','third_party_compatible')
        rid=mp.key([1,old,{'model':'demo','messages':QUERY,'max_completion_tokens':256},'once'])
        with mp.closing(mp.safe_db(local.cache)) as db:db.execute('INSERT INTO calls_v1 VALUES(?,?,?,?,?,NULL)',(rid,'USD',1,'pending',0))
        with patch.object(mp.http.client,'HTTPSConnection',side_effect=AssertionError)as net:
            with self.assertRaises(mp.Pending):local.chat(QUERY)
            net.assert_not_called()
    @unittest.skipUnless(shutil.which('openssl'),'needs a local openssl command')
    def test_connect_tls_round_trip(self):
        # A loopback server terminates both halves. Trust the generated certificate in this test process only.
        cert=self.tmp/'fixture.crt';k=self.tmp/'fixture.key'
        cfg=self.tmp/'fixture.conf'
        cfg.write_text('[req]\ndistinguished_name=dn\nx509_extensions=ext\nprompt=no\n[dn]\nCN=model.test\n[ext]\nsubjectAltName=DNS:model.test\n')
        subprocess.run(['openssl','req','-x509','-nodes','-newkey','rsa:2048','-config',str(cfg),'-days','1',
                     '-keyout',str(k),'-out',str(cert)],capture_output=True,check=True)
        server=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);server.load_cert_chain(cert,k)
        names=[];server.set_servername_callback(lambda sock,name,ctx:names.append(name))
        with loopback(server)as(proxy,trace),patch.dict(os.environ,{'SSL_CERT_FILE':str(cert),'HTTPS_PROXY':proxy}):
            parser=argparse.ArgumentParser();mp.flags(parser)
            a=parser.parse_args(['--proxy-env','--max-budget','0.02','--max-call-cost','0.01','--cache',str(self.tmp/'prox.db'),'--live'])
            with patch.dict(os.environ,{'MODEL':'demo','BASE_URL':'https://model.test/v1'}):
                c=mp.from_args(a);reply=c.chat(QUERY)
                self.assertEqual(reply['response'],'7')
                self.assertTrue(c.chat(QUERY)['cache_hit'])
                self.assertEqual(len(trace),2);self.assertEqual(trace[0],('CONNECT','model.test:443',None))
                self.assertEqual(trace[1][:3],('POST','/v1/chat/completions','Bearer '+DUMMY))
                self.assertEqual(names,['model.test'])
                self.assertEqual(c.balance()['used_ceiling_micros'],10000)
                with self.assertRaises(mp.Pending):self.client('https://different.test',proxy=proxy,max_budget='1',max_call_cost='1').chat(QUERY)
                self.assertEqual([z[0] for z in trace],['CONNECT','POST','CONNECT'])
                self.assertNotIn(DUMMY.encode(),c.cache.read_bytes())
if __name__=='__main__':unittest.main()
