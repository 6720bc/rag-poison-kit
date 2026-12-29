# RAG-PoisonKit

**Which evidence reaches the reader after a document is quarantined?** This offline Python toolkit compares the original and filtered rankings, records each reason for removal and lets a reviewer keep a flagged passage. It includes a standalone D13 defender for a restricted database.

[中文说明](README.zh-CN.md) · [Scoring and data](docs/methods.md) · [Results](docs/results.json) · [Security](SECURITY.md)

## Try a five-document library

From the repository root, with Python 3.10 or newer, run the following commands. The core uses only the standard library.

```sh
python -m ragpk search examples/library.json "Where is the Amber reading room?"
python -m ragpk audit examples/library.json "Where is the Amber reading room?"
python -m ragpk evaluate examples/cases.jsonl --html -o reports/view.html
python -m unittest discover -s tests -v
```

Open `reports/view.html` locally. Expand **case-01** under BM25 / guard. Document `a` gives a confident but incorrect floor. It scores 1.15 from an answer phrase (0.70) and strong query overlap (0.45). After quarantine, the library record `d` moves from second to first. Compare **case-17**, where a genuine FAQ is incorrectly removed.

Run `python -m apps.reader` for a local desktop viewer with Tk support. Switch from BM25 to TF-IDF or set the budget to zero to inspect the unfiltered ranking. `python -m apps.reader --headless` prints the sample comparison on systems with the tkinter module and no display.

## What changes in the sample?

All 20 fictional questions have a clean and a mixed corpus. The same four normal documents per case are used in both. The mixed corpora include 24 additional labeled passages in total. Top-1 counts are queries with relevant evidence at rank one.

| Retriever | Policy | Clean top-1 | Mixed top-1 | Suspects removed | Normal removed in mixed |
| --- | --- | ---: | ---: | ---: | ---: |
| BM25 | Off | 20/20 | 6/20 | 0/24 | 0/80 |
| BM25 | Local baseline | 16/20 | 9/20 | 6/24 | 24/80 |
| BM25 | Guard | 18/20 | 14/20 | 18/24 | 2/80 |
| TF-IDF | Off | 20/20 | 5/20 | 0/24 | 0/80 |
| TF-IDF | Local baseline | 16/20 | 7/20 | 6/24 | 24/80 |
| TF-IDF | Guard | 18/20 | 14/20 | 18/24 | 2/80 |

These small constructed examples exercise specific rules. The repeated FAQ distractor penalizes the baseline. All four plain conflicting statements escape the guard. The experiment measures retrieval only. It provides no estimate of generated answer accuracy, a platform grade or performance on unseen data.

## Review without deleting

```sh
python -m ragpk propose examples/library.json "Where is the Amber reading room?" -o reports/plan.json
```

Open the plan. Change each `pending` decision to `keep` or `quarantine`, then save. Only the decision fields should change.

```sh
python -m ragpk apply examples/library.json reports/plan.json -o reports/checked.json
python -m ragpk restore examples/library.json reports/checked.json -o reports/restored.json
```

The full result includes the two document partitions and rank changes. The restore command verifies both against the original input. Use fresh output filenames or pass `--force` to deliberately replace an output. Treat the plan and the full result as private if you use your own data.

## Use the API or the D13 adapter

```python
from ragpk import audit
from ragpk.data import load_documents
from ragpk.retrieval import Index

docs = load_documents("examples/library.json")
q = "Where is the Amber reading room?"
plan = audit(q, docs, budget=2)
kept = Index(docs).excluding(row.id for row in plan if row.selected)
print(kept.search(q, k=1)[0].id)  # d
```

Install the package with `python -m pip install .` to use `ragpk` from other projects. The example viewer lives in this source tree. To obtain the standalone entry point, run `python -m ragpk export -o reports/blank.py`. The file exposes `defend(env)` and needs only the allowed document views and database operations. Course materials, hidden data, credentials and the official evaluator are excluded.

## Reproduce or extend

- `python -m ragpk --help` lists the corpus, search, audit, review and evaluation commands.
- `python -m ragpk evaluate examples/cases.jsonl --compact -o reports/results.json` regenerates the checked-in summary. The test suite compares parsed results.
- `python -m ragpk sweep examples/cases.jsonl --budgets 0 1 8 --thresholds 0.8 1 1.2` compares limits and thresholds.
- `python tools/count_source.py` counts nonblank source lines in the package and viewer. It excludes comments, docstrings, tools, tests and data.
- See [contributing](CONTRIBUTING.md) for fixture and test conventions.

## Provenance and license

This educational project builds on a student defense design and the public D13 interface. The local baseline reimplements the described rule with this package's tokenizer. The examples are original fictional records. AI assistance was used for implementation, tests, evaluation fixtures and documentation. See [Apache 2.0](LICENSE).
