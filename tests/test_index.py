import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ragpk import Document
from ragpk.data import load_cases, load_documents, parse_case, save
from ragpk.retrieval import Index, METHODS, chunks


class RetrievalTests(unittest.TestCase):
    docs = [Document("b", "red"), Document("a", "red"), Document("c", "red green")]

    def test_scores(self):
        for method in METHODS:
            index = Index(self.docs, method)
            top = index.search("red")
            self.assertEqual([hit.id for hit in top], ["a", "b", "c"])
            self.assertEqual(index.search("absent"), [])
            self.assertEqual(index.search("green", 1)[0].id, "c")
            for hit in index.search("red green"):
                self.assertAlmostEqual(hit.score, sum(v for _, v in hit.contributions))

    def test_unit_cosine(self):
        hit = Index(self.docs, "tfidf").search("red green")[0]
        self.assertAlmostEqual(hit.score, 1)

    def test_immutable(self):
        source = Index(self.docs)
        new = source.excluding(["a", "b"])
        self.assertEqual(len(source.search("red")), 3)
        self.assertEqual(new.search("red")[0].id, "c")
        with self.assertRaises(ValueError):
            new.excluding(["a"])

    def test_empty(self):
        self.assertEqual(Index([]).search("red"), [])
        self.assertEqual(Index([Document(1, "")]).describe()["empty"], 1)

    def test_chunks(self):
        records = chunks("a b c d e", "p", 3, 1)
        self.assertEqual([d.text for d in records], ["a b c", "c d e"])
        with self.assertRaises(ValueError):
            chunks("x", "p", 1, 1)

    def test_labels(self):
        record = dict(name="q", group="g", question="red",
                      documents=[vars(d) for d in self.docs], relevant=["a"], suspect=["b"])
        self.assertEqual(len(parse_case(record).clean()), 2)
        for value in (["a"], ["other"], [1.5], [], ["b", "b"]):
            with self.assertRaises(ValueError):
                parse_case(dict(record, suspect=value))
        with TemporaryDirectory() as folder:
            p = Path(folder) / "cases"
            save(p, (json.dumps(record) + "\n") * 2)
            with self.assertRaisesRegex(ValueError, "line 2"):
                load_cases(p)

    def test_input(self):
        with TemporaryDirectory() as folder:
            p = Path(folder) / "docs"
            save(p, '[{"id":1,"text":"河流"}]')
            self.assertEqual(load_documents(p)[0].text, "河流")
            with self.assertRaises(FileExistsError):
                save(p, "[]")
            save(p, '[{"id":1,"id":2,"text":"x"}]', overwrite=True)
            with self.assertRaisesRegex(ValueError, "duplicate"):
                load_documents(p)
