"""Decision guards use counts, never names, payment IDs or activity traces."""
import json
import unittest
from pathlib import Path
from maintain import review, unique

EMPTY = json.loads(Path(__file__).with_name('review.example.json').read_bytes())


def stages(**data):
    record = {**EMPTY, **data}
    before = record.copy()
    result = review(record)
    if result["mutations"] or before != record:
        raise AssertionError('Review must remain advisory')
    return result['advisory']


class ReviewTests(unittest.TestCase):
    def test_missing_evidence(self):
        self.assertEqual(set(stages().values()), {'not-started'})
        self.assertEqual(stages(days_since_release=7)['day7'], 'unknown')
        self.assertEqual(stages(days_since_release=7,external_first_result=0)['day7'], 'improve-entry')
        self.assertEqual(stages(days_since_release=6,external_first_result=1)['day7'], 'not-due')
        self.assertEqual(stages(days_since_release=7,external_first_result=1)['day7'], 'keep')

    def test_cohort(self):
        for n, repeat, status in [(9, 8, 'check-distribution'), (10,None,'unknown'),
                                  (10,2,'merge'), (10,3,'keep')]:
            actual = stages(days_since_release=30, external_first_result=n, first_ten_users=n,
                            returned_with_new_task=repeat)
            self.assertEqual(actual['day30'], status)
            self.assertEqual(actual['day90'], 'not-due')

    def test_ninety_days(self):
        for size, teams, answer in [(2,0,'unknown'),(10,0,'freeze-expansion'),(10,None,'unknown'),
                                    (1,1,'consider-hosting')]:
            self.assertEqual(stages(days_since_release=90, external_first_result=size,
                                    first_ten_users=size, adopting_teams=teams)['day90'], answer)

    def test_renewals_separate_from_adoption(self):
        cohort = dict(days_since_offer=60, first_ten_quotes=10, paid_once=3, paid_new_version=2,
                      second_purchase_window_closed=True, positive_contribution=True)
        self.assertEqual(stages(**cohort)['offer'], 'repeat-pilot')
        self.assertEqual(stages(**cohort)['day90'], 'not-started')
        for change, label in [(dict(paid_new_version=1), 'one-off-only'), (dict(paid_once=2), 'stop-offer'),
                              (dict(first_ten_quotes=9), 'check-distribution'),
                              (dict(positive_contribution=None), 'costs-unknown'),
                              (dict(positive_contribution=False), 'reprice'),
                              (dict(second_purchase_window_closed=False), 'await-mature-window')]:
            self.assertEqual(stages(**{**cohort, **change})['offer'], label)

    def test_invalid_evidence(self):
        for data in [dict(first_ten_users=True), dict(positive_contribution=1), dict(unknown=1),
                     dict(days_since_offer=-1), dict(external_first_result=0), dict(paid_once=1),
                     dict(days_since_offer=59, second_purchase_window_closed=True),
                     dict(days_since_offer=61, first_ten_quotes=4, paid_once=5),
                     dict(days_since_offer=61, first_ten_quotes=11), dict(days_since_release=10,
                          external_first_result=2, first_ten_users=2, returned_with_new_task=3)]:
            with self.assertRaises(ValueError):
                stages(**data)
        with self.assertRaises(ValueError):
            unique([('a',1),('a',2)])


if __name__ == '__main__':
    unittest.main()
