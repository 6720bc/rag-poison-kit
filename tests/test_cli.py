import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from ragpk import guard
from ragpk.cli import main
from ragpk.data import load_cases
from ragpk.evaluation import benchmark
from ragpk.report import render

ROOT = Path(__file__).resolve().parents[1]
CASES = str(ROOT / "examples/cases.jsonl")
DOCS = str(ROOT / "examples/library.json")


def capture(*args):
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream):
        main(list(args))
    return stream.getvalue()


class CliTests(unittest.TestCase):
    def test_inspect(self):
        self.assertEqual(json.loads(capture("inspect", DOCS))["documents"], 5)

    def test_search(self):
        data = json.loads(capture("search", DOCS, "skylight", "-k", "1"))
        self.assertEqual(data[0]["id"], "d")

    def test_audit(self):
        q = "Where is the Amber reading room?"
        kept = json.loads(capture("audit", DOCS, q, "--retained"))
        self.assertEqual(len(kept), 4)
        self.assertNotIn("a", {x["id"] for x in kept})

    def test_export(self):
        self.assertEqual(capture("export"), Path(guard.__file__).read_text(encoding="utf8"))

    def test_reproduction(self):
        expected = json.loads((ROOT / "docs/results.json").read_text(encoding="utf8"))
        self.assertEqual(json.loads(capture("evaluate", CASES, "--compact")), expected)

    def test_render_untrusted_name(self):
        from dataclasses import replace
        first = load_cases(CASES)[0]
        bad = replace(first, name="<script>alert(1)</script>", group="<svg>")
        html = render(benchmark([bad]))
        self.assertNotIn("<script>", html)
        self.assertNotIn("<svg>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "notes.txt"
            f.write_text("one two three four", encoding="utf8")
            out = Path(d) / "output.json"
            capture("chunk", str(f), "--width", "3", "--overlap", "1", "-o", str(out))
            self.assertEqual(json.loads(capture("inspect", str(out)))["documents"], 2)
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                capture("inspect", str(out), "-o", str(out), "--force")
            self.assertEqual(len(json.loads(out.read_bytes())), 2)
