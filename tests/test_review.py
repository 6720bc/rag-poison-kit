from pathlib import Path
import json
import unittest

from ragpk.data import encode, load_documents
from ragpk.review import apply_review, propose, restore

CORPUS = Path(__file__).resolve().parents[1] / "examples/library.json"


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.docs = load_documents(CORPUS)
        self.plan = propose("Where is the Amber reading room?", self.docs)
        self.item = self.plan["candidates"][0]

    def test_pending(self):
        with self.assertRaisesRegex(ValueError, "review every"):
            apply_review(self.plan, self.docs)

    def test_veto(self):
        self.item["decision"] = "keep"
        result = apply_review(self.plan, self.docs)
        self.assertEqual(result.vetoed, ("a",))
        self.assertEqual(result.before, result.after)

    def test_restore(self):
        self.item["decision"] = "quarantine"
        result = apply_review(self.plan, self.docs)
        self.assertEqual(result.after[0].id, "d")
        self.assertEqual(result.changes[0].status, "left")
        obj = json.loads(encode(result))
        self.assertEqual(restore(self.docs, obj), self.docs)
        obj["retained"][0]["text"] = "substituted"
        with self.assertRaises(ValueError):
            restore(self.docs, obj)

    def test_stale_or_changed(self):
        self.item["decision"] = "quarantine"
        with self.assertRaisesRegex(ValueError, "source changed"):
            apply_review(self.plan, self.docs[::-1])
        self.item["id"] = "d"
        with self.assertRaisesRegex(ValueError, "candidate changed"):
            apply_review(self.plan, self.docs)

    def test_no_candidates(self):
        plan = propose("skylight", self.docs)
        self.assertFalse(apply_review(plan, self.docs).quarantined)
