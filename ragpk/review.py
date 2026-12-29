"""Human review of a proposed quarantine, bound to an exact source snapshot.

A reviewer can veto removals but cannot expand the algorithm's scope.
The source digest detects stale reviews. It does not authenticate reviewers.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from .data import encode, parse_documents, read_text, _unique_fields
from .guard import Document, audit, unique_documents
from .retrieval import Index

VERSION = 1
CHOICES = ("pending", "keep", "quarantine")


@dataclass(frozen=True)
class Change:
    id: str | int
    rank_before: int | None
    rank_after: int | None
    status: str


@dataclass(frozen=True)
class ReviewResult:
    source_sha256: str
    retained: tuple[Document, ...]
    quarantined: tuple[Document, ...]
    vetoed: tuple
    before: tuple
    after: tuple
    changes: tuple[Change, ...]


def fingerprint(docs):
    return hashlib.sha256(encode(tuple(docs)).encode("utf8")).hexdigest()


def propose(question, documents, *, budget=8, threshold=1.0):
    if not isinstance(question, str) or not question.strip():
        raise ValueError("provide a question for review")
    docs = unique_documents(documents)
    plan = audit(question, docs, budget=budget, threshold=threshold)
    by_id = {doc.id: doc for doc in docs}
    candidates = []
    for finding in plan:
        if not finding.selected:
            continue
        candidates.append({
            "id": finding.id,
            "decision": "pending",
            "score": finding.score,
            "signals": [name for name, _ in finding.signals],
            "preview": by_id[finding.id].text[:240],
        })
    return dict(version=VERSION, source_sha256=fingerprint(docs), question=question,
                budget=budget, threshold=threshold, candidates=candidates)


def read_plan(path):
    try:
        return json.loads(read_text(path), object_pairs_hook=_unique_fields)
    except RecursionError as exc:
        raise ValueError("review nested too deeply") from exc


def _verify(plan, docs):
    if not isinstance(plan, dict) or type(plan.get("version")) is not int:
        raise ValueError("expected a versioned review")
    if plan["version"] != VERSION:
        raise ValueError("unsupported review version")
    if plan.get("source_sha256") != fingerprint(docs):
        raise ValueError("source changed; regenerate the review")
    if type(plan.get("threshold")) not in (int, float):
        raise ValueError("invalid threshold")
    if type(plan.get("budget")) is not int:
        raise ValueError("invalid budget")
    expected = propose(plan.get("question"), docs, budget=plan["budget"],
                       threshold=plan["threshold"])
    if expected.keys() != plan.keys():
        raise ValueError("unexpected review fields")
    candidates = plan["candidates"]
    if not isinstance(candidates, list) or len(candidates) != len(expected["candidates"]):
        raise ValueError("candidate count changed")
    for actual, original in zip(candidates, expected["candidates"]):
        if not isinstance(actual, dict):
            raise ValueError("invalid candidate")
        choice = actual.get("decision")
        if choice not in CHOICES:
            raise ValueError("unknown review decision")
        if choice == "pending":
            raise ValueError("review every candidate before applying")
        original["decision"] = choice
        if encode(actual) != encode(original):
            raise ValueError("candidate changed; only edit decision")


def rank_changes(before, after):
    prior = {hit.id: n for n, hit in enumerate(before, start=1)}
    current = {hit.id: n for n, hit in enumerate(after, start=1)}
    result = []
    for key in dict.fromkeys([*prior, *current]):
        first = prior.get(key)
        last = current.get(key)
        if first is None:
            status = "entered"
        elif last is None:
            status = "left"
        elif last < first:
            status = "up"
        elif last > first:
            status = "down"
        else:
            status = "unchanged"
        result.append(Change(key, first, last, status))
    return tuple(result)


def apply_review(plan, documents, *, method="bm25", k=3):
    docs = unique_documents(documents)
    _verify(plan, docs)
    approved = {x["id"] for x in plan["candidates"] if x["decision"] == "quarantine"}
    vetoed = tuple(x["id"] for x in plan["candidates"] if x["decision"] == "keep")
    retained = tuple(doc for doc in docs if doc.id not in approved)
    isolated = tuple(doc for doc in docs if doc.id in approved)
    index = Index(docs, method)
    before = tuple(index.search(plan["question"], k))
    after = tuple(index.excluding(approved).search(plan["question"], k))
    return ReviewResult(plan["source_sha256"], retained, isolated, vetoed,
                        before, after, rank_changes(before, after))


def restore(original, reviewed):
    """Verify the retained/isolated partition before restoring original order."""
    original = unique_documents(original)
    if not isinstance(reviewed, dict) or reviewed.get("source_sha256") != fingerprint(original):
        raise ValueError("wrong original snapshot")
    kept = parse_documents(reviewed.get("retained"))
    removed = parse_documents(reviewed.get("quarantined"))
    combined = unique_documents(kept + removed)
    if set(combined) != set(original):
        raise ValueError("documents changed since review")
    return original
