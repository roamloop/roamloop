"""Offline checks for the C19 example and the paired six-candidate replay."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import splice


class Splice(unittest.TestCase):
    def test_choice_without_key(self):
        for offered, schema, keep in [(True, True, True), (True, False, False),
                                      (True, None, False), (False, True, False)]:
            names = dict(offered=offered, schema=schema, input_tokens=5)
            full = dict(input_tokens=99)
            self.assertEqual(splice.choose(names, full), (names, 5) if keep else (full, 104))

    def test_recorded_c19(self):
        trap = splice.compute()["c19_en"]
        self.assertEqual(trap["missing"]["response"],
                         dict(name="delete_sheet", arguments=dict(path="budget.xlsx", sheet="Plan")))
        self.assertEqual(trap["choice"]["response"], dict(no_match=True))
        self.assertEqual(trap["present"]["response"]["name"], "describe_sheet")
        self.assertEqual(trap["choice_present"], trap["present"])
        self.assertNotIn("describe_sheet", trap["missing"]["options"])

    def test_totals(self):
        s = splice.compute()["six"]
        self.assertEqual((s["n"], s["tasks"], s["names_legal"], s["fallback"]), (48, 24, 25, 23))
        self.assertEqual((s["dispatch_match"], s["dispatch_inputs"]), (42, 56839))
        self.assertEqual((s["trim_match"], s["trim_inputs"]), (48, 53978))
        self.assertEqual(s["kept_mismatch"],
                         ["C04/zh", "C11/en", "C11/zh", "C12/en", "C22/en", "C22/zh"])
        self.assertEqual(len({r["question"] for r in s["pairs"]}), 48)
        self.assertEqual(sum(r["dispatch_inputs"] for r in s["pairs"]), 56839)

    def test_omit_absent_keep_cutoffs(self):
        rows = splice.readout.load()
        names = next(r for r in rows if r["panel"] == "six" and
                     r["model_requested"] == splice.MODEL and r["arm"] == "names")
        names["status"] = "unreturned"
        self.assertEqual(splice.replay(rows)["n"], 47)
        names.update(status="limit", offered=False, schema=None)
        self.assertEqual(splice.replay(rows)["n"], 48)
        with self.assertRaises(ValueError):
            splice.replay(rows + [names])


if __name__ == "__main__":
    unittest.main()
