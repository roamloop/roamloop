"""Regression tests for the separate, replay-only portable cohort."""
import collections
import unittest

import cross_retest as c
import main as m


class CrossRetest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qs = m.tasks(m.BASE / 'tasks.json')
        cls.rows = list(m.iter_records(c.DATA))[:648]
        cls.report = c.original()

    def test_independent_source_and_slots(self):
        self.assertEqual(len(self.rows), 648)
        self.assertEqual(self.report['settings'], {
            'api_options': 'portable', 'token_field': 'max_tokens', 'limit': 128, 'seed_sent': False,
        })
        expected = {(model, q, arm, trial) for pair in c.PAIRS.values() for model in pair
                    for q in self.qs for arm in c.ARM for trial in (1, 2, 3)}
        self.assertEqual({(r['model_requested'], r['task_id'], r['arm'], r['trial'])
                          for r in self.rows}, expected)
        self.assertEqual({r['source'] for r in self.rows}, {'third_party_compatible'})
        self.assertEqual(len({r['model_returned'] for r in self.rows if r['model_returned']}), 4)
        self.assertTrue(all(set(r) == c.FIELDS for r in self.rows))
        self.assertFalse({'endpoint_ref', 'response_id', 'model_header', 'manifest'} & c.FIELDS)

    def test_task_equal_scores_and_flips(self):
        missing = {(r['task_id'], r['trial']) for r in self.rows if r['status'] == 'unreturned'}
        for family, pair in self.report['pairs'].items():
            for split, size in [('main', 12), ('holdout', 6)]:
                report = pair[split]
                self.assertEqual(report['n'], size)
                self.assertEqual(report['planned_blocks'], 3 * size)
                changes = []
                for v, model in zip(c.VERSIONS, c.PAIRS[family]):
                    test = [r for r in self.rows if r['model_requested'] == model
                            and self.qs[r['task_id']].get('split', 'main') == split]
                    passed = {}
                    for arm in c.ARM:
                        observed = [r for r in test if r['arm'] == arm and r['status'] != 'unreturned']
                        slot = [r for r in observed if (r['task_id'], r['trial']) not in missing]
                        raw = report['raw'][v + '_' + arm]
                        self.assertEqual(raw['attempts'], len(observed))
                        self.assertEqual(raw['unreturned'], 3 * size - len(observed))
                        self.assertEqual(raw['excluded'], len(observed) - len(slot))
                        scored = {(r['task_id'], r['trial']): r['status'] == 'ok' and
                                  m.grade(r['response'], self.qs[r['task_id']]['answer']) == 'pass'
                                  for r in slot}
                        actual = report['cells'][v + '_' + arm]
                        self.assertEqual(actual['passed'], sum(scored.values()))
                        self.assertEqual(actual['attempts'], len(scored))
                        self.assertEqual(len(scored), report['common_blocks'])
                        self.assertEqual(actual['cached_tokens_rows'],
                                         sum(r['cached_tokens'] is not None for r in slot))
                        passed[arm] = {key for key, ok in scored.items() if ok}
                    up = len(passed['full'] - passed['bare'])
                    down = len(passed['bare'] - passed['full'])
                    self.assertEqual(report['flips'][v], {'rescued': up, 'lost': down})
                    self.assertAlmostEqual(report['per_run_gain'][v], (up-down)/len(scored))
                    attempts = collections.Counter(q for q, _ in scored)
                    counts = {a: collections.Counter(q for q, _ in passed[a]) for a in c.ARM}
                    gain = sum((counts['full'][q] - counts['bare'][q]) / n
                               for q, n in attempts.items()) / len(attempts)
                    self.assertAlmostEqual(report['gains'][v]['value'], gain)
                    wins = {k: {q for q, n in counts[k].items() if 2*n > attempts[q]} for k in c.ARM}
                    self.assertEqual(set(report['majority'][v]['full_only']), wins['full'] - wins['bare'])
                    self.assertEqual(set(report['majority'][v]['bare_only']), wins['bare'] - wins['full'])
                    changes.append(gain)
                self.assertAlmostEqual(report['delta']['value'], changes[1] - changes[0])
                self.assertEqual(report['delta']['tasks'], size)

    def test_incomplete_or_inconsistent_rows_fail_closed(self):
        first = self.rows[0]
        for bad in [self.rows[1:], self.rows + [first], [first] + self.rows[:-1]]:
            with self.assertRaises(ValueError):
                c.validate(bad, self.qs)
        for field, value in [('job_hash', ''), ('trial', True), ('source', 'official'),
                             ('model_returned', 'conflicting'), ('arm', 'foreign'),
                             ('model_requested', 'another'), ('passed', True),
                             ('response_id', 'extra'), ('cached_tokens', -1)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                c.validate([{**first, field: value}, *self.rows[1:]], self.qs)

    def test_common_blocks_across_both_families(self):
        missing = [r for r in self.rows if r['status'] == 'unreturned']
        excluded = {(r['task_id'], r['trial']) for r in missing}
        self.assertEqual(self.report['observed'], 648-len(missing))
        self.assertEqual(self.report['common_blocks'], 54-len(excluded))
        for row in missing:
            self.assertTrue(all(row[key] is None for key in ('response', 'model_returned', *c.USAGE)))
        for pair in self.report['pairs'].values():
            for key in ('records', 'excluded'):
                for row in pair[key]:
                    self.assertEqual((row['task_id'], row['trial']) in excluded, key == 'excluded')
                    self.assertEqual(row['passed'], row['reason'] == 'pass')
        self.assertEqual(sum(len(p['excluded']) for p in self.report['pairs'].values()),
                         12*len(excluded)-len(missing))

    def test_published_counts_and_strict_fence_check(self):
        r = self.report
        self.assertEqual((r['planned'], r['observed'], r['common_blocks']), (648, 643, 49))
        self.assertEqual({(x['model_requested'], x['task_id'], x['arm'], x['trial'])
                          for x in r['missing']}, {
            ('gpt-4.1','H05','full',3), ('gpt-5.4','H04','short',1),
            ('claude-sonnet-4-6','H05','full',2), ('claude-sonnet-4-6','H06','bare',2),
            ('claude-sonnet-5-6','H02','short',1),
        })
        expected = {
            'gpt': ([21,27,20,34,36,36], [13]*6),
            'sonnet': ([6,17,21,12,16,16], [7,9,11,11,9,10]),
        }
        for family, pair in r['pairs'].items():
            for i, split in enumerate(('main','holdout')):
                s = pair[split]
                self.assertEqual(s['common_blocks'], (36, 13)[i])
                self.assertEqual([x['passed'] for x in s['cells'].values()], expected[family][i])
                self.assertEqual([x['fence_only_extra'] for x in s['cells'].values()],
                                 [0,0,0,0,1,0] if family == 'sonnet' and i == 0 else [0]*6)
            # A complete split must agree with the original frozen estimator.
            original = m.matrix(pair['records'], self.qs, 'main')
            for key in ('old','new','delta'):
                left = pair['main']['delta'] if key=='delta' else pair['main']['gains'][key]
                right = original['delta'] if key=='delta' else original['gains'][key]
                self.assertEqual(left['tasks'],right['tasks'])
                self.assertAlmostEqual(left['value'],right['value'],places=14)
                for a,b in zip(left['interval'], right['interval']):
                    self.assertAlmostEqual(a,b,places=14)
        rows = [z for pair in r['pairs'].values() for z in pair['records'] + pair['excluded']]
        extra = [z for z in rows if z['fence_only']]
        self.assertEqual(len(extra), 1)
        row = extra[0]
        self.assertEqual((row['model_requested'], row['task_id'], row['arm'], row['trial']),
                         ('claude-sonnet-5-6', 'D08', 'full', 1))
        self.assertFalse(row['passed'])
        self.assertEqual(row['reason'], 'format')
        answer = self.qs['D08']['answer']
        for text in ['comment\n' + row['response'], row['response'] + ' after',
                     row['response'].replace('500', '580'), row['response'] * 2]:
            self.assertFalse(c.fenced_json_only({**row, 'response':text}, answer))

    def test_replay_matches_browser(self):
        self.assertEqual(m.digest(c.render(self.report)),
                         '0ba5cc9e5f45f71ddebd5da21fa5cfde3d3d5dc98053780783b07de4ca617846')
        counts = collections.Counter(r['model_requested'] for r in self.rows)
        for family, pair in self.report['pairs'].items():
            self.assertEqual(len(pair['records']), self.report['common_blocks']*6)
            expected = sum(r['model_requested'] in c.PAIRS[family] for r in self.report['missing'])
            self.assertEqual(len(pair['records']) + len(pair['excluded']) + expected, 324)
            for model in c.PAIRS[family]:
                self.assertEqual(counts[model], 162)


class ExpandedRetest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qs = m.tasks(m.BASE/'tasks.json')
        cls.rows = list(m.iter_records(c.DATA))
        cls.report = c.compute()

    def test_earlier_evidence_identical(self):
        report = self.report
        self.assertEqual(len(self.rows), 972)
        self.assertEqual(report['original'], c.original())
        self.assertEqual(m.digest(m.compact(c.brief(report['original']))+'\n'), c.ORIGINAL_SUMMARY)
        self.assertEqual({r['model_requested'] for r in self.rows[648:]}, set(c.THIRD_IDS))
        self.assertEqual({r['model_requested']:r['model_returned'] for r in self.rows[648:]
                          if r['status'] != 'unreturned'}, c.THIRD_IDS)
        self.assertTrue(all(set(r) == c.FIELDS for r in self.rows))
        self.assertEqual(set(collections.Counter(x['model_requested'] for x in self.rows).values()),{162})
        self.assertEqual(len({r['job_hash'] for r in self.rows}), 972)
        view = m.BASE/'cohort.js'
        if view.exists():
            self.assertEqual(view.read_text(encoding='utf8'), c.render(report))

    def test_all_six_match_each_others_denominators(self):
        missing = [r for r in self.rows if r['status'] == 'unreturned']
        omitted = {(r['task_id'],r['trial']) for r in missing}
        self.assertEqual(self.report['common_blocks'], 54 - len(omitted))
        self.assertEqual(self.report['observed'], 972 - len(missing))
        self.assertEqual(sum(len(s['excluded']) for s in self.report['pairs'].values()),
                         len(omitted)*18-len(missing))
        for name, result in self.report['pairs'].items():
            observed = {(r['task_id'], r['trial']) for r in result['records']}
            self.assertFalse(observed & omitted)
            self.assertEqual(len(observed),54-len(omitted))
            self.assertEqual(len(result['records']),9*len(observed))
            for split in ('main', 'holdout'):
                group=result[split]
                ids=[q for q in self.qs if self.qs[q].get('split','main')==split]
                matched={(q,n)for q in ids for n in (1,2,3)}-omitted
                self.assertEqual(len(matched),group['common_blocks'])
                gains=[]
                for v, model in zip(c.POINTS,c.EXPANDED[name]):
                    success={}
                    for arm in c.ARM:
                        key=v+'_'+arm
                        raw=[r for r in self.rows if r['model_requested']==model and r['arm']==arm
                             and r['task_id'] in ids and r['status']!='unreturned']
                        scores={(r['task_id'],r['trial']):int(r['status']=='ok' and
                                m.grade(r['response'],self.qs[r['task_id']]['answer'])=='pass')
                                for r in raw}
                        success[arm]={i for i in matched if scores[i]}
                        cell=group['cells'][key]
                        self.assertEqual(cell['attempts'],len(matched))
                        self.assertEqual(cell['passed'],len(success[arm]))
                        row=group['raw'][key]
                        self.assertEqual((row['passed'],row['attempts'],row['unreturned']),
                                         (sum(scores.values()),len(raw),len(ids)*3-len(raw)))
                        self.assertEqual(row['excluded'],len(raw)-len(matched))
                    deltas=[]
                    for q in ids:
                        slots={i for i in matched if i[0]==q}
                        if slots:
                            deltas.append((len(slots & success['full'])-len(slots & success['bare']))/len(slots))
                    actual=sum(deltas)/len(deltas)
                    self.assertAlmostEqual(group['gains'][v]['value'],actual)
                    gains.append(actual)
                self.assertAlmostEqual(group['delta']['value'],gains[1]-gains[0])
                if name=='sonnet':
                    self.assertEqual(group['third_role'],'cross_series_reference')
                    self.assertNotIn('third_minus_new', group)
                    self.assertNotIn('third_minus_old', group)
                else:
                    self.assertAlmostEqual(group['third_minus_new']['value'],gains[2]-gains[1])
                    self.assertAlmostEqual(group['third_minus_old']['value'],gains[2]-gains[0])

    def test_observed_third_points(self):
        self.assertEqual(self.report['sha256'], 'd636903350f9703279ee2f2afb65ec1ab18ad1b74d09580650938dedd75c2780')
        self.assertEqual((self.report['observed'],self.report['common_blocks']),(967,49))
        self.assertEqual(self.report['missing'],self.report['original']['missing'])
        all_replies = []
        for name, group in self.report['pairs'].items():
            all_replies.extend(group['records']+group['excluded'])
            third=[r for r in group['records']+group['excluded'] if r['version']=='third']
            self.assertEqual(len(third),162)
            self.assertEqual(sum(r['passed']for r in third),162 if name=='gpt'else 77)
            expected=([36]*3,[13]*3) if name=='gpt'else ([13,13,14],[10,11,9])
            for j, split in enumerate(('main','holdout')):
                stats=group[split]
                self.assertEqual([stats['cells']['third_'+a]['passed'] for a in c.ARM],expected[j])
                self.assertEqual([stats['cells']['third_'+a]['fence_only_extra'] for a in c.ARM],
                                 [0,5,0]if name=='sonnet' and j==0 else [0]*3)
                self.assertEqual(stats['gains']['third']['tasks'],(12,6)[j])
                if name=='gpt' or j==0:
                    self.assertEqual(stats['gains']['third']['value'],0)
            self.assertEqual(group['main']['flips']['third'],
                             {'rescued':0,'lost':0}if name=='gpt'else{'rescued':8,'lost':8})
        self.assertEqual(sum(r['passed']for r in all_replies),682)
        self.assertEqual(sum(r['fence_only']for r in all_replies),6)
        self.assertEqual([sum(r[k]for r in all_replies)for k in c.USAGE],[243721,14913,0])

    def test_missing_and_mixed_identity_in_six(self):
        for rows in (self.rows[:-1], self.rows + [self.rows[-1]]):
            with self.assertRaises(ValueError):
                c.validate(rows,self.qs,expanded=True)
        pos=next(i for i,r in enumerate(self.rows) if i>=648 and r['status']=='ok')
        for field,value in [('model_returned','other'), ('arm','wrong'), ('source','official')]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                c.validate(self.rows[:pos]+[{**self.rows[pos],field:value}]+self.rows[pos+1:],
                           self.qs,expanded=True)


if __name__ == '__main__':
    unittest.main()
