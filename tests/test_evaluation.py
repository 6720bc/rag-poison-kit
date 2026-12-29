from pathlib import Path
import unittest

from ragpk.data import load_cases
from ragpk.evaluation import benchmark, sensitivity, summarize, trial

CASES = Path(__file__).resolve().parents[1] / "examples" / "cases.jsonl"


class EvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = load_cases(CASES)

    def test_no_filter(self):
        row = benchmark(self.cases, policies=("off",))["runs"][0]
        rates = row["summary"]["rates"]
        self.assertEqual(rates["mixed_delta"], 0)
        self.assertIsNone(rates["precision"])
        self.assertEqual(rates["fpr"], 0)

    def test_denominators(self):
        summary = summarize(trial(c) for c in self.cases)
        count = summary["counts"]
        self.assertEqual(count["normal"], 80)
        self.assertEqual(count["caught"] + count["missed"], 24)
        self.assertEqual(count["false_positive"] + count["caught"], count["removed"])
        self.assertEqual(sum(summary["changes"].values()), 20)

    def test_paired(self):
        row = trial(self.cases[0])
        self.assertEqual(row.change(), "recovered")
        self.assertEqual(row.rank(), 1)
        self.assertFalse(set(row.suspect) & set(row.clean_before))

    def test_sweep(self):
        results = sensitivity(self.cases[:1], [1.5, 1, 1], [0, 1])
        self.assertEqual(len(results), 8)
        self.assertEqual(results[0]["recall"], 0)
        with self.assertRaises(ValueError):
            sensitivity(self.cases, [], [1])

    def test_k(self):
        one = trial(self.cases[0], k=1)
        self.assertLessEqual(len(one.mixed_after), 1)
        self.assertEqual(one.counts()["reciprocal_rank"], one.first("mixed_after"))

    def test_case_fingerprint(self):
        a = benchmark(self.cases[:1])
        b = benchmark(self.cases[:1], budget=1)
        self.assertEqual(a["cases_sha256"], b["cases_sha256"])
        self.assertNotEqual(a["cases_sha256"], benchmark(self.cases[1:2])["cases_sha256"])
