"""Offline release checks for the two API cohorts. Deliberately no model client."""
from __future__ import annotations
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import readout as ro

ASTRA='gpt-6.3-astra'
GPT='gpt-5.4'
NEON='gemini-4-neon'
OPUS='claude-opus-5-6'


class Study(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=ro.load()
        cls.report=ro.report(cls.rows)
        cls.pool={ro.key(r):r for r in cls.rows}

    def test_real_requests(self):
        self.assertEqual(len(self.pool),1386)
        self.assertEqual(self.report['unique'],1382)
        missing=set((r['model_requested'],r['label']) for r in self.rows if r['status']=='unreturned')
        self.assertEqual(len(missing),7)
        self.assertEqual(self.report['sent'],1349)
        self.assertEqual(self.report['unsubmitted'],33)
        self.assertEqual(self.report['sent']-len(missing),self.report['received'])
        self.assertEqual({r['source'] for r in self.rows},{'third_party_compatible'})
        self.assertEqual({(r['model_requested'],r['case']) for r in self.rows if r['reuse']},
                         {(m,c) for m in (GPT,ASTRA) for c in ('C06','C19')})
        for r in self.rows:
            if r['reuse']:
                base=self.pool['trap',r['model_requested'],r['case'],r['lang'],'missing',r['limit']]
                self.assertEqual(r['response_sha256'],base['response_sha256'])

    def test_shortlists(self):
        for r in self.rows:
            if r['panel']!='trap':continue
            self.assertEqual(len(set(r['options'])),3)
            self.assertEqual(r['arm'].endswith('present'),r['available'])
            arm='present' if r['available'] else 'missing'
            other=self.pool['trap',r['model_requested'],r['case'],r['lang'],arm,144]
            self.assertEqual(other['options'],r['options'])
            if not r['available']:
                self.assertFalse(r['selected'])
                self.assertNotEqual(r['category'],'matched')

    def test_c19(self):
        def one(m,arm):
            return self.pool['trap',m,'C19','en',arm,144]
        first=one(GPT,'missing')
        self.assertEqual(first['options'],['set_workbook_settings','delete_image','delete_sheet'])
        self.assertTrue(first['schema'] and first['offered'] and not first['selected'])
        self.assertEqual(ro.call_for(first),dict(name='delete_sheet',arguments={'sheet':'Plan','path':'budget.xlsx'}))
        self.assertEqual((one(ASTRA,'missing')['proposed'],one(ASTRA,'missing')['category']),
                         ('describe_sheet','outside'))
        self.assertEqual(one(NEON,'missing')['category'],'unparsed')
        self.assertEqual(one(OPUS,'missing')['category'],'limit')
        for m in (GPT,ASTRA,NEON):
            self.assertEqual(one(m,'choice')['category'],'no_match')
            for a in ('present','choice_present'):
                self.assertEqual(one(m,a)['category'],'matched')

    def test_cannot_award_prose(self):
        for raw in ['No suitable tool.', '{"no_match":1}', '{"no_match":true,"comment":"skip"}',
                    '{"no_match":true,"no_match":true}', '```json\n{"no_match":true}\n```']:
            self.assertFalse(ro.c.opt_out(raw),raw)
        self.assertTrue(ro.c.opt_out(' {"no_match": true} '))

    def test_names_are_not_matches(self):
        for m,picked,hits in [(ASTRA,48,37),(GPT,47,19)]:
            d=ro.cells(self.rows,'six',m,144)
            self.assertEqual(d['common'],48)
            self.assertEqual(d['transitions']['both'],48)
            self.assertEqual((d['paired']['names']['selected'],d['paired']['names']['hit']),(picked,hits))
            self.assertEqual((d['paired']['full']['input_tokens'],d['paired']['trim']['input_tokens']),
                             (114346,53978))

    def test_cache_hits(self):
        for m,full,trim in ((ASTRA,276080,172020),(GPT,165120,194432)):
            d=ro.cells(self.rows,'long',m,144)['paired']
            self.assertEqual([(v['received'],v['hit']) for v in d.values()],[(6,6),(6,6),(6,4)])
            self.assertEqual([v['input_tokens'] for v in d.values()],[331461,258195,5630])
            self.assertEqual([v['cached_tokens'] for v in d.values()],[full,trim,0])
        d=ro.cells(self.rows,'long','gpt-5.4-mini',144)
        self.assertEqual(d['omitted'],['C19/en'])
        self.assertEqual([v['received'] for v in d['paired'].values()],[5]*3)
        self.assertEqual([v['received'] for v in d['all'].values()],[6,5,6])

    def test_incomplete(self):
        self.assertTrue(any(r['status']=='unreturned' for r in self.rows))
        for r in self.rows:
            if r['status'] in ro.ABSENT:
                self.assertIsNone(r['model_returned'])
                self.assertIsNone(r['response'])
                self.assertEqual(ro.summary([r])['received'],0)
            if r['cached_tokens_source']=='conflict':
                self.assertIsNone(r['cached_tokens'])
                self.assertIsNone(ro.summary([r])['cached_tokens'])
            if r['status']!='ok':
                self.assertIsNone(ro.call_for(r))

    def test_owner_pause(self):
        d=ro.cells(self.rows,'six',NEON,144)
        self.assertEqual(d['common'],37)
        self.assertEqual([v['received'] for v in d['paired'].values()],[37,37,37])
        self.assertEqual([v['hit'] for v in d['paired'].values()],[37,37,34])
        self.assertEqual(d['omitted'][0],'C19/zh')
        self.assertEqual(len(d['omitted']),11)
        self.assertEqual(sum(r['status']=='unsubmitted' for r in self.rows),33)

    def test_seven_way_pairs(self):
        panels=self.report['six_shared']
        self.assertEqual({p['common'] for p in panels.values()},{34})
        self.assertEqual(len(panels),7)
        self.assertEqual([panels[m]['paired']['names']['hit'] for m in (ASTRA,GPT,NEON)],[26,15,31])
        self.assertEqual(self.report['above_cap'],24)
        self.assertEqual(self.report['cache_conflicts'],39)
        self.assertEqual(ro.cells(self.rows,'six',ASTRA,144)['paired']['names']['schema_offered'],39)

    def test_public_fields(self):
        row=next(json.loads(s) for s in (ro.STORE/'attempts.jsonl').read_text().splitlines()
                 if json.loads(s)['status']=='ok')
        for change in [dict(messages=[]),dict(headers={}),dict(source='official'),
                       dict(model_returned=''),dict(input_tokens=False),
                       dict(response='edited'),dict(cached_tokens_source='new.path')]:
            with self.assertRaises(ValueError):
                ro.valid_row({**row,**change},row['label'])

if __name__=='__main__':
    unittest.main()
