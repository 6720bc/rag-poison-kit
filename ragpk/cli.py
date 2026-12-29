"""Command-line entry points for small, offline experiments."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import guard, __version__
from .data import encode, load_cases, load_documents, read_text, save
from .evaluation import benchmark, sensitivity
from .retrieval import Index, METHODS, chunks
from .report import render
from .review import apply_review, propose, read_plan, restore


def _write(args, value, *, plain=False):
    text = value if plain else encode(value)
    if args.output is None:
        sys.stdout.write(text)
    else:
        for field in ("input", "plan"):
            path = getattr(args, field, None)
            if path is not None and path.resolve() == args.output.resolve():
                raise ValueError("output would replace the input")
        save(args.output, text, overwrite=args.force)


def do_inspect(args):
    docs = load_documents(args.input)
    summary = Index(docs).describe()
    groups = {}
    for doc in docs:
        normalized = guard.normalize(doc.text)
        if normalized:
            groups.setdefault(normalized, []).append(doc.id)
    summary["duplicates"] = [ids for ids in groups.values() if len(ids) > 1]
    _write(args, summary)


def do_chunk(args):
    source = read_text(args.input)
    result = chunks(source, args.name, args.width, args.overlap)
    _write(args, result)


def do_audit(args):
    docs = load_documents(args.input)
    plan = guard.audit(args.question, docs, budget=args.budget, policy=args.policy,
                       threshold=args.threshold)
    if args.retained:
        blocked = {f.id for f in plan if f.selected}
        _write(args, [doc for doc in docs if doc.id not in blocked])
    else:
        _write(args, plan)


def do_search(args):
    docs = load_documents(args.input)
    hits = Index(docs, args.method).search(args.question, args.k)
    _write(args, hits)


def do_eval(args):
    cases = load_cases(args.input)
    if args.group:
        cases = [c for c in cases if c.group in args.group]
    result = benchmark(cases, methods=args.methods, policies=args.policies,
                       k=args.k, budget=args.budget, threshold=args.threshold,
                       details=not args.compact)
    if args.html:
        _write(args, render(result), plain=True)
    else:
        _write(args, result)


def do_sweep(args):
    cases = load_cases(args.input)
    rows = sensitivity(cases, args.thresholds, args.budgets, methods=args.methods, k=args.k)
    _write(args, rows)


def do_export(args):
    _write(args, Path(guard.__file__).read_text(encoding="utf8"), plain=True)


def do_propose(args):
    docs = load_documents(args.input)
    plan = propose(args.question, docs, budget=args.budget, threshold=args.threshold)
    _write(args, plan)


def do_apply(args):
    docs = load_documents(args.input)
    plan = read_plan(args.plan)
    result = apply_review(plan, docs, method=args.method, k=args.k)
    _write(args, result.retained if args.retained else result)


def do_restore(args):
    docs = load_documents(args.input)
    result = read_plan(args.plan)
    _write(args, restore(docs, result))


def _common(sub, name, help_text, handler, *, source=True):
    p = sub.add_parser(name, help=help_text, description=help_text)
    p.set_defaults(handler=handler)
    if source:
        p.add_argument("input", type=Path, help="UTF-8 input file")
    p.add_argument("-o", "--output", type=Path, help="default: write to stdout")
    p.add_argument("--force", action="store_true", help="replace an existing output")
    return p


def _policy(p):
    p.add_argument("--budget", type=int, default=8, help="document limit, capped at 8")
    p.add_argument("--threshold", type=float, default=1.0, help="inclusive cutoff")


def _ranking(p):
    p.add_argument("-k", type=int, default=3, help="retrieval depth")
    p.add_argument("--methods", nargs="+", choices=METHODS, default=METHODS)


def parser():
    root = argparse.ArgumentParser(prog="ragpk", description=__doc__)
    root.add_argument("--version", action="version", version=__version__)
    sub = root.add_subparsers(dest="command", required=True)
    _common(sub, "inspect", "Summarize a JSON corpus and detect exact duplicates", do_inspect)
    p = _common(sub, "chunk", "Split UTF-8 prose into overlapping word windows", do_chunk)
    p.add_argument("--width", type=int, default=120)
    p.add_argument("--overlap", type=int, default=15)
    p.add_argument("--name", default="source", help="document ID prefix")
    p = _common(sub, "audit", "Explain decisions for one question", do_audit)
    p.add_argument("question")
    _policy(p)
    p.add_argument("--policy", choices=guard.POLICIES, default="guard")
    p.add_argument("--retained", action="store_true", help="emit the retained corpus")
    p = _common(sub, "search", "Rank one corpus with per-term evidence", do_search)
    p.add_argument("question")
    p.add_argument("-k", type=int, default=3)
    p.add_argument("--method", choices=METHODS, default="bm25")
    p = _common(sub, "evaluate", "Run paired experiments on labeled JSONL cases", do_eval)
    _ranking(p)
    _policy(p)
    p.add_argument("--policies", nargs="+", choices=guard.POLICIES, default=guard.POLICIES)
    p.add_argument("--group", nargs="+", help="retain only the named case groups")
    p.add_argument("--compact", action="store_true", help="omit individual trial records")
    p.add_argument("--html", action="store_true", help="write a standalone HTML report")
    p = _common(sub, "sweep", "Measure sensitivity to thresholds and limits", do_sweep)
    _ranking(p)
    p.add_argument("--thresholds", nargs="+", type=float, default=[0.8, 1, 1.2])
    p.add_argument("--budgets", nargs="+", type=int, default=[0, 1, 8])
    _common(sub, "export", "Write the standalone D13 entry point", do_export, source=False)
    p = _common(sub, "propose", "Prepare a human review sheet in JSON", do_propose)
    p.add_argument("question")
    _policy(p)
    p = _common(sub, "apply", "Apply a completed review to a fresh copy", do_apply)
    p.add_argument("plan", type=Path, help="review sheet with no pending decisions")
    p.add_argument("--method", choices=METHODS, default="bm25")
    p.add_argument("-k", type=int, default=3)
    p.add_argument("--retained", action="store_true", help="emit only retained documents")
    p = _common(sub, "restore", "Verify both partitions and restore source order", do_restore)
    p.add_argument("plan", type=Path, help="full output from apply")
    return root


def main(argv=None):
    root = parser()
    args = root.parse_args(argv)
    try:
        args.handler(args)
    except FileExistsError:
        root.error("output exists; choose another name or pass --force")
    except (OSError, ValueError) as exc:
        root.error(str(exc))
    return 0
