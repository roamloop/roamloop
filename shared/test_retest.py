"""End-to-end CLI checks with a temporary ledger and an isolated loopback stub."""
import http.server
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import closing

SHARED = Path(__file__).resolve().parent
FREE = ('--live', '--local-free', '--max-budget', '0')
PAID = ('--live', '--max-call-cost', '0.01', '--currency', 'CNY')
SNAPSHOT = 'fixture-2026'


class Stub(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        host = self.server
        data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        host.calls.append((self.path, self.headers.get('Authorization'), data))
        model, header = host.versions.pop(0) if host.versions else (SNAPSHOT, SNAPSHOT)
        self.send_response(host.status)
        self.send_header('Content-Type', 'application/json')
        if header:
            self.send_header('X-Model-ID', header)
        for name, version in host.extra_headers:
            self.send_header(name, version)
        self.end_headers()
        reason, usage = host.usage.pop(0) if host.usage else ('stop', None)
        choice = dict(finish_reason=reason, message=dict(content=host.answer))
        self.wfile.write(json.dumps(dict(model=model, choices=[choice], usage=usage)).encode())


class Retest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.db = self.tmp / 'calls.sqlite3'
        self.script = SHARED / 'retest.py'
        self.server = http.server.HTTPServer(('127.0.0.1', 0), Stub)
        self.server.calls = []
        self.server.status = 200
        self.server.versions = []
        self.server.extra_headers = []
        self.server.usage = []
        self.server.answer = '{"answer":["003","007"]}'
        self.addCleanup(self.server.server_close)
        worker = threading.Thread(target=self.server.serve_forever, args=(.01,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(self.server.shutdown)
        self.env = {k: os.environ[k] for k in ('PATH', 'LANG', 'SystemRoot', 'COMSPEC', 'PATHEXT')
                    if k in os.environ}
        self.env.update(HOME=str(self.tmp), BASE_URL='http://127.0.0.1:' + str(self.server.server_port),
                        MODEL='demo', API_KEY=''.join(('loopback', '-fixture')), PYTHONUTF8='1',
                        HTTPS_PROXY='unsupported://unused', PYTHONDONTWRITEBYTECODE='1')

    def invoke(self, *args, fail=None):
        command = [sys.executable, '-B', str(self.script), *args, '--cache', str(self.db)]
        proc = subprocess.run(command, cwd=self.tmp, env=self.env, capture_output=True,
                              text=True, timeout=25)
        for private in (str(self.tmp), self.env['API_KEY'], self.env['BASE_URL']):
            self.assertNotIn(private, proc.stdout + proc.stderr)
        if fail is not None:
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn(fail, proc.stderr)
            self.assertEqual(proc.stdout, '')
            return
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_plan_never_opens_cache_or_contacts_server(self):
        self.env.pop('MODEL')
        for study, count, total in (('a02', 9, 162), ('a07', 8, 320)):
            result = self.invoke(study)
            self.assertEqual((result['planned'], result['full_planned']), (count, total))
            self.assertEqual((result['invocations'], result['network']), (0, False))
            self.assertIsNone(result['gross_ceiling_micros'])
        s = self.invoke('a07', '--schema', '--full', '--max-call-cost', '0.01')
        self.assertEqual((s['scope'], s['planned'], s['gross_ceiling_micros']), ('full', 320, 3200000))
        self.assertEqual(self.invoke('a02', '--full')['decode_ceiling'], 162 * 128)
        self.assertEqual(self.server.calls, [])
        self.assertFalse(self.db.exists())

    def test_guards(self):
        self.invoke('a02', '--live', '--local-free', fail='--max-budget')
        self.invoke('a02', '--live', '--max-budget', '10', fail='--max-call-cost')
        self.invoke('a02', *FREE, '--max-calls', '8', fail='--max-calls')
        self.invoke('a02', *FREE, '--proxy', 'http://127.0.0.1:1', fail='proxy')
        self.invoke('a02', '--sample', '0', fail='cases')
        self.invoke('a02', '--sample', '19', fail='cases')
        self.invoke('a02', '--replay', *FREE, fail='--replay')
        self.invoke('a02', '--replay', fail='Incomplete cache')
        self.invoke('a02', '--schema', fail='--schema')
        self.invoke('public', fail='--capture')
        self.env.pop('MODEL')
        self.invoke('a02', *FREE, fail='MODEL')
        self.assertEqual(self.server.calls, [])

    def test_budget_replay_and_extension(self):
        self.invoke('a02', *PAID, '--max-budget', '0.08', fail='Insufficient')
        self.assertFalse(self.server.calls)
        args = ('a02', *PAID, '--max-budget', '0.09')
        summary = self.invoke(*args)
        self.assertEqual(summary['score']['main']['arms']['full'], {'attempts': 3, 'passed': 3})
        self.assertEqual((summary['source'], summary['model_requested'], summary['model_returned']),
                         ('local_server', 'demo', SNAPSHOT))
        self.assertEqual(summary['ledger']['used_ceiling_micros'], 90000)
        self.assertIsNone(summary['usage']['fee_micros'])
        self.assertEqual(summary['usage']['fee_basis'], {'unknown': 9})
        self.assertEqual((summary['network'], summary['invocations']), (True, 9))
        self.assertEqual(len(self.server.calls), 9)
        for path, auth, payload in self.server.calls:
            self.assertEqual((path, auth), ('/v1/chat/completions', None))
            self.assertEqual(set(payload), {'model', 'messages', 'max_completion_tokens'})
        again = self.invoke(*args)
        self.assertEqual((again['cached_at_start'], again['new_ceiling_micros']), (9, 0))
        self.assertEqual((again['network'], again['invocations']), (False, 0))
        replay = self.invoke('a02', '--replay', '--currency', 'CNY', '--out', 'saved.jsonl')
        self.assertEqual((replay['network'], replay['invocations']), (False, 0))
        self.assertEqual(replay['score'], summary['score'])
        log = self.tmp / 'saved.jsonl'
        rows = [json.loads(line) for line in log.read_text().splitlines()]
        self.assertTrue(all(r['cache_hit'] and r['fee_micros'] is None for r in rows))
        if os.name == 'posix':
            self.assertFalse(log.stat().st_mode & 0o077)
        self.invoke('a02', *PAID, '--sample', '2', '--max-budget', '0.17', fail='Insufficient')
        self.assertEqual(len(self.server.calls), 9)
        larger = self.invoke('a02', *PAID, '--sample', '2', '--max-budget', '0.18')
        self.assertEqual((larger['cached_at_start'], len(self.server.calls)), (9, 18))
        self.assertNotIn(self.env['API_KEY'].encode(), self.db.read_bytes() + log.read_bytes())

    def test_tool_delivery_and_seeded_payload(self):
        self.server.answer = '{"tool":"vendor_quote","args":{"count":40,"days":5}}'
        args = ('a07', *FREE, '--token-field', 'max_tokens', '--api-options', 'seeded',
                '--expected-model', SNAPSHOT, '--proxy-env')
        for extra in ((), ('--schema',)):
            result = self.invoke(*args, *extra)
            group = result['score']['all/main/delivery']
            self.assertEqual((group['tasks'], group['pairs'], group['after']['deliver']), (1, 2, 2))
            self.assertEqual(result['ledger']['used_ceiling_micros'], 0)
        self.assertEqual(len(self.server.calls), 16)
        for _, auth, data in self.server.calls:
            self.assertIsNone(auth)
            self.assertEqual(set(data), {'model', 'messages', 'max_tokens', 'seed', 'temperature', 'top_p'})

    def test_identity_stops_immediately_and_on_restart(self):
        for i, (versions, reason) in enumerate((
            ([(None, None)], 'Missing'),
            ([(SNAPSHOT, 'different')], 'conflicting'),
            ([(SNAPSHOT, None), ('changed', None)], 'changed')
        )):
            self.env['MODEL'] = 'fixture-' + str(i)
            self.server.versions = versions.copy()
            count = len(self.server.calls)
            for _ in range(2):
                self.invoke('a02', *FREE, fail=reason)
                self.assertEqual(len(self.server.calls), count + len(versions))
        self.env['MODEL'] = 'pinned'
        self.invoke('a02', *FREE, '--expected-model', 'required', fail='changed')

    def test_lost_provider_reply_is_never_retried(self):
        self.server.status = 503
        for _ in range(2):
            self.invoke('a02', *PAID, '--max-budget', '0.09', fail='unknown')
        self.assertEqual(len(self.server.calls), 1)
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute('SELECT state,ceiling FROM calls_v1').fetchall(), [('pending', 10000)])

    def test_repeated_or_alternate_model_headers(self):
        for name in ('X-Model-ID', 'OpenAI-Model', 'X-OpenAI-Model', 'X-Model'):
            self.server.extra_headers = [(name, 'other')]
            self.env['MODEL'] = 'fixture-' + name
            count = len(self.server.calls)
            for _ in range(2):
                self.invoke('a02', *FREE, fail='conflicting')
                self.assertEqual(len(self.server.calls), count + 1)
        with closing(sqlite3.connect(self.db)) as db:
            for (raw,) in db.execute('SELECT result FROM calls_v1'):
                row = json.loads(raw)
                self.assertEqual(row['identity_status'], 'conflict')
                self.assertEqual(row['model_headers'], [SNAPSHOT, 'other'])
        self.server.extra_headers = [('X-Model-ID', SNAPSHOT), ('OpenAI-Model', SNAPSHOT)]
        self.env['MODEL'] = 'agree'
        self.assertEqual(self.invoke('a02', *FREE)['model_returned'], SNAPSHOT)

    def test_usage_and_failed_generations_stay_in_denominator(self):
        self.server.usage = [('stop', {'prompt_tokens': 4, 'completion_tokens': 2})] * 7 + [
            ('length', {'prompt_tokens': 4}), ('content_filter', {'prompt_tokens': 4})]
        summary = self.invoke('a02', *FREE)
        u = summary['usage']
        self.assertEqual((u['rows'], u['input_tokens'], u['output_tokens_rows']), (9, 36, 7))
        self.assertIsNone(u['output_tokens'])
        self.assertEqual(u['status'], {'ok': 7, 'limit': 1, 'other': 1})
        self.assertEqual((u['fee_micros'], u['fee_basis']), (0, {'user_declared_local': 9}))
        arms = summary['score']['main']['arms'].values()
        self.assertEqual(sum(a['attempts'] for a in arms), 9)
        self.assertEqual(sum(a['passed'] for a in arms), 7)
        again = self.invoke('a02', '--replay')
        self.assertEqual((again['usage'], again['score']), (u, summary['score']))
        self.assertEqual(len(self.server.calls), 9)

    def test_journal_mismatch_prevents_new_calls(self):
        args = ('a02', *FREE, '--out', 'run.jsonl')
        self.invoke(*args)
        path = self.tmp / 'run.jsonl'
        text = path.read_text()
        path.write_text(text.replace(SNAPSHOT, 'wrong'))
        self.invoke(*args, fail='disagree')
        path.write_text(text)
        self.env['MODEL'] = 'another'
        self.invoke(*args, fail='disagree')
        self.assertEqual(len(self.server.calls), 9)

    def test_public_module_groups_whole_cases(self):
        # offline_tests copies shared/ without studies/. Use a self-contained contract fixture.
        shared = self.tmp / 'shared'
        shared.mkdir()
        for name in ('retest.py', 'model_port.py', 'experiments.py'):
            shutil.copyfile(SHARED / name, shared / name)
        self.script = shared / 'retest.py'
        folder = self.tmp / 'studies/definitions'
        folder.mkdir(parents=True)
        (folder / 'frontier.py').write_text("""
def jobs(capture):
    if not (capture / 'verified').is_file():
        raise ValueError('Invalid capture')
    return [dict(label='public-'+case+arm, seed=42, limit=10, meta=dict(case=case),
                 messages=[dict(role='user',content=case+arm)])
            for arm in ('a','b') for case in ('one','two')]
def score(rows):
    return {'count':len(rows), 'cases':len({r['meta']['case'] for r in rows})}
""")
        args = ('public', '--capture', 'data')
        self.invoke(*args, *FREE, fail='capture')
        self.assertFalse(self.server.calls)
        (self.tmp / 'data').mkdir()
        (self.tmp / 'data/verified').touch()
        self.assertEqual(self.invoke(*args)['planned'], 2)
        sample = self.invoke(*args, *FREE)
        self.assertEqual((sample['scope'], sample['score']), ('sample', {'count': 2, 'cases': 1}))
        summary = self.invoke(*args, *FREE, '--full')
        self.assertEqual((summary['scope'], summary['score']), ('full', {'count': 4, 'cases': 2}))
        self.assertEqual(len(self.server.calls), 4)


if __name__ == '__main__':
    unittest.main()
