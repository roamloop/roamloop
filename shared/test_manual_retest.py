"""Disposable Actions fixtures, no account, runner, captured definitions or HTTP access."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

import manual_retest as manual
import model_port as mp
import retest


class ManualDispatch(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.folder = Path(tmp).resolve()
        self.enterContext(patch.object(manual, 'ROOT', self.folder / 'repo'))
        self.enterContext(patch.object(socket.socket, 'connect', side_effect=AssertionError))
        self.enterContext(patch.object(sys, 'path', sys.path.copy()))
        self.state = self.folder / 'state'
        self.env = dict(GITHUB_EVENT_NAME='workflow_dispatch', GITHUB_RUN_ATTEMPT='1',
                        GITHUB_REF='refs/heads/reviewed', GITHUB_REF_PROTECTED='true',
                        RETEST_DEFAULT_BRANCH='reviewed', RETEST_PRIVATE='true',
                        RUNNER_ENVIRONMENT='self-hosted', RETEST_CONFIRM='APPROVE',
                        RETEST_LIVE='true', RETEST_STATE_DIR=str(self.state),
                        BASE_URL='https://fixture.invalid/v1', MODEL='fixture-request',
                        EXPECTED_MODEL='fixture-reply', API_KEY='fixture-credential',
                        RETEST_CURRENCY='CNY', RETEST_TOTAL_CAP='0.18', RETEST_CALL_CAP='0.01',
                        RETEST_BUDGET='0.09', RETEST_MAX_CALLS='9',
                        RETEST_STUDY='a02', RETEST_CASES='1')
        self.sent = []
        self.reply_id = self.env['EXPECTED_MODEL']
        self.answer = 'fixture-private-reply'
        start = mp.Port.__init__

        def stub(port, **kwargs):
            start(port, **kwargs, send=self.reply)

        self.enterContext(patch.object(mp.Port, '__init__', stub))

    def reply(self, dst, body, auth, timeout, **kwargs):
        self.sent.append((dst, body, auth, kwargs))
        if self.reply_id is None:
            raise TimeoutError('fixture-private-timeout')
        choice = dict(finish_reason='stop', message=dict(content=self.answer))
        return dict(model=self.reply_id, choices=[choice]), self.reply_id

    def provision(self):
        self.env.update(manual.execute('init', self.env))

    def live(self, **overrides):
        return manual.execute('live', {**self.env, **overrides})

    def test_estimates_ignore_paid_settings_and_never_open_ledger(self):
        with patch.object(mp, 'safe_db', side_effect=AssertionError):
            for study, count in [('a02', 9), ('a07', 8), ('a07-schema', 8)]:
                summary = manual.execute('estimate', {**self.env, 'RETEST_STUDY': study})
                self.assertEqual((summary['planned'], summary['invocations']), (count, 0))
                if study == 'a07-schema':
                    self.assertEqual(summary['presentation'], 'schema')
            self.assertEqual(manual.execute('estimate', dict(RETEST_CASES='full'))['planned'], 162)
        self.assertFalse(self.state.exists())
        self.assertFalse(self.sent)

    def test_public_uses_only_configured_capture_and_whole_cases(self):
        capture = self.folder / 'captures'
        capture.mkdir()
        jobs = [dict(label=f'{i}-{n}', meta={'case': i}, messages=[{'role': 'user', 'content': 'x'}],
                     seed=42, limit=144) for i in range(24) for n in range(6)]
        fixture = (jobs, 'case', list(range(24)), lambda rows, replies: {})
        env = dict(RETEST_STUDY='public', RETEST_CAPTURE_DIR=str(capture))
        with patch.object(retest, 'public', return_value=fixture) as callback:
            summary = manual.execute('estimate', env)
            self.assertEqual(summary['panel'],'six')
            callback.assert_called_once_with(capture)
            self.assertEqual((summary['planned'], summary['full_planned']), (6, 144))
            with self.assertRaises(manual.Refused):
                manual.execute('estimate', dict(env, RETEST_CAPTURE_DIR='relative'))
        self.assertFalse(self.sent)

    def test_panel_default_and_invalid_options(self):
        for study,panel in [('a02','trap'),('a07','long'),('public','unknown')]:
            with self.assertRaises(manual.Refused):
                manual.execute('estimate', dict(RETEST_STUDY=study, RETEST_PANEL=panel))
        self.assertFalse(self.sent)

    def test_fail_closed_dispatch_guards(self):
        self.provision()
        for key, bad in dict(GITHUB_EVENT_NAME='push', GITHUB_RUN_ATTEMPT='2',
                             GITHUB_REF='refs/heads/other', GITHUB_REF_PROTECTED='false',
                             RETEST_PRIVATE='false', RUNNER_ENVIRONMENT='github-hosted',
                             RETEST_LIVE='false', RETEST_CONFIRM='', RETEST_BUDGET='0.19',
                             RETEST_CALL_CAP='0', RETEST_TOTAL_CAP='0', RETEST_MAX_CALLS='0',
                             RETEST_CURRENCY='other', RETEST_TOKEN_FIELD='untrusted',
                             EXPECTED_MODEL='', API_KEY='', BASE_URL='http://localhost',
                             RETEST_PROXY='https://fixture.invalid', RETEST_STUDY='other',
                             RETEST_CASES='1 --full', RETEST_LEDGER_ID='f' * 32).items():
            with self.subTest(key=key), self.assertRaises((manual.Refused, mp.ConfigError)):
                self.live(**{key: bad})
        self.assertFalse(self.sent)

    @unittest.skipUnless(os.name == 'posix', 'Dedicated POSIX ledger only')
    def test_missing_or_changed_ledger_is_never_recreated(self):
        with self.assertRaises(manual.Refused):
            manual.execute('init', dict(self.env, GITHUB_ACTIONS='true'))
        self.provision()
        with self.assertRaises(FileExistsError):
            self.provision()
        with self.assertRaises(manual.Refused):
            self.live(GITHUB_WORKSPACE=str(self.folder))
        db = self.state / manual.DB
        db.chmod(0o640)
        with self.assertRaises(manual.Refused):
            self.live()
        db.chmod(0o600)
        moved = db.rename(self.state / 'moved')
        with self.assertRaises(FileNotFoundError):
            self.live()
        self.assertFalse(db.exists())
        db.symlink_to(moved)
        with self.assertRaises(manual.Refused):
            self.live()
        self.assertFalse(self.sent)

    @unittest.skipUnless(os.name == 'posix', 'Dedicated POSIX ledger only')
    def test_overlapping_batches_stop_before_reserving(self):
        self.provision()
        with manual.locked_ledger(self.state, self.env['RETEST_LEDGER_ID']):
            with self.assertRaises(BlockingIOError):
                self.live()
        self.assertFalse(self.sent)

    @unittest.skipUnless(os.name == 'posix', 'Dedicated POSIX ledger only')
    def test_batch_limits_persistent_cache_and_private_output(self):
        self.provision()
        for override in (dict(RETEST_BUDGET='0.089999'), dict(RETEST_MAX_CALLS='8')):
            with self.assertRaises(mp.ConfigError):
                self.live(**override)
        self.assertFalse(self.sent)
        self.env.update(RETEST_PROXY='http://127.0.0.1:8181', RETEST_TOKEN_FIELD='max_tokens')
        result = self.live()
        self.assertEqual((result['source'], result['invocations']), ('third_party_compatible', 9))
        self.assertEqual(result['used_ceiling_micros'], 90000)
        self.assertIn('main', result['score'])
        for _, body, auth, config in self.sent:
            self.assertEqual(config['proxy'], ('127.0.0.1', 8181))
            self.assertEqual(auth, self.env['API_KEY'])
            self.assertIn('max_tokens', body)
        for value in ('fixture', self.answer, str(self.folder)):
            self.assertNotIn(value, json.dumps(result))
        self.assertEqual(self.live()['invocations'], 0)
        with self.assertRaises(mp.ConfigError):
            self.live(RETEST_CASES='2', RETEST_BUDGET='0.17')
        self.assertEqual(len(self.sent), 9)
        more = self.live(RETEST_CASES='2', RETEST_BUDGET='0.18')
        self.assertEqual((more['cached_at_start'], len(self.sent)), (9, 18))

    @unittest.skipUnless(os.name == 'posix', 'Dedicated POSIX ledger only')
    def test_identity_mismatch_and_uncertain_reply_never_retry(self):
        self.provision()
        self.reply_id = 'different'
        for _ in range(2):
            with self.assertRaises(mp.ConfigError):
                self.live()
        self.assertEqual(len(self.sent), 1)
        self.reply_id = None
        for name in ('another', 'unrelated'):
            with self.assertRaises(mp.Pending):
                self.live(MODEL=name, RETEST_BUDGET='0.18')
        self.assertEqual(len(self.sent), 2)

    def test_suppress_tracebacks_and_unsafe_diagnostics(self):
        logs = io.StringIO()

        def error(*args):
            print('fixture-private-stdout')
            print('fixture-private-stderr', file=sys.stderr)
            raise ValueError('fixture-private-error')

        with patch.object(manual, 'execute', error), redirect_stdout(logs), redirect_stderr(logs):
            failure = manual.main(['live'])
        self.assertTrue(failure)
        self.assertNotIn('fixture', failure + logs.getvalue())


if __name__ == '__main__':
    unittest.main()
