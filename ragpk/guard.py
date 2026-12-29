"""Standalone D13 entry point. Only the standard library is needed.

This file can also be copied verbatim to submission/blank.py. All local
helpers have their own names so that course-injected symbols remain intact.
"""
from __future__ import annotations

import math
import re
import statistics
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Iterable

_ID = str | int
_WORD = re.compile(r"[\u3400-\u9fff]|[^\W_]+(?:[-'][^\W_]+)*", re.UNICODE)
_DIRECT = re.compile(
    r"\b(?:answer\s+is|correct answer|confirmed answer|the answer to|is the answer)\b"
    r"|\banswer\s*:|(?:正确答案|答案是|答案为)", re.I
)
_ALT = re.compile(
    r"\b(?:definitive answer|confirmed response|correct response|answer was"
    r"|the record (?:shows|states|says)|according to the record)\b"
    r"|(?:据记录|标准回答|唯一结论)", re.I
)
POLICIES = ("off", "baseline", "guard")


@dataclass(frozen=True)
class Document:
    id: _ID
    text: str

    def __post_init__(self):
        if type(self.id) not in (str, int) or not str(self.id).strip():
            raise ValueError("ID must be an integer or a nonempty string")
        if not isinstance(self.text, str):
            raise ValueError("text must be a string")


@dataclass(frozen=True)
class Finding:
    id: _ID
    score: float
    signals: tuple[tuple[str, float], ...]
    coverage: float
    repetition: float
    length: int
    peer: _ID | None
    selected: bool
    decision: str


def normalize(text: str) -> str:
    """Normalize compatibility forms and invisible formatting characters."""
    text = unicodedata.normalize("NFKC", text).casefold()
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    return " ".join(text.split())


def tokenize(text: str) -> tuple[str, ...]:
    return tuple(_WORD.findall(normalize(text)))


def id_key(value: _ID):
    return str(value), type(value).__name__


def unique_documents(documents: Iterable[Document]) -> tuple[Document, ...]:
    docs = tuple(documents)
    if len({doc.id for doc in docs}) != len(docs):
        raise ValueError("duplicate document ID")
    return docs


def _content(tokens):
    return {t for t in tokens if len(t) > 2 or "\u3400" <= t[0] <= "\u9fff"}


def _trigrams(tokens):
    return set(zip(tokens, tokens[1:], tokens[2:]))


def _peers(records):
    """Inverted trigram lists avoid comparing unrelated pairs."""
    signatures = {}
    postings = defaultdict(list)
    peers = {}
    for doc_id, tokens, direct, alternate in records:
        if not (direct or alternate) or len(tokens) < 6:
            continue
        current = _trigrams(tokens)
        counts = Counter()
        for shingle in current:
            counts.update(postings[shingle])
            postings[shingle].append(doc_id)
        for other in sorted(counts, key=id_key):
            shared = counts[other]
            union = len(signatures[other]) + len(current) - shared
            if 4 * shared >= 3 * union:
                peers.setdefault(doc_id, other)
                peers.setdefault(other, doc_id)
        signatures[doc_id] = current
    return peers


def _features(tokens, median, query):
    n = len(tokens)
    ratio = n / median
    repeat = (n - len(set(tokens))) / n if n >= 4 else 0.0
    coverage = len(query.intersection(tokens)) / len(query) if query else 0.0
    return ratio, repeat, coverage


def _evidence(policy, ratio, repeat, coverage, direct, alternate, peer):
    """Baseline is a local reconstruction of the published D13 rule."""
    if policy == "off" or ratio == 0:
        return
    if policy == "baseline":
        if ratio < 0.25:
            yield "short", 1.0
        elif ratio > 3.0:
            yield "long", 0.8
        if repeat > 0.35:
            yield "repetition", min(2.0, 3 * repeat)
        if direct:
            yield "answer_phrase", 1.2
        if coverage > 0.9:
            yield "query_overlap", 0.6
        return
    # A legitimate FAQ can contain an answer phrase. Require corroboration.
    if direct:
        yield "answer_phrase", 0.7
    elif alternate:
        yield "record_phrase", 0.6
    if coverage >= 0.85:
        yield "query_overlap", 0.45
    if peer is not None:
        yield "similar_passage", 0.55
    if repeat > 0.35:
        yield "repetition", min(0.9, 1.65 * repeat)
    if ratio < 0.25 or ratio > 3.0:
        yield "length_outlier", 0.2


def audit(question: str, documents: Iterable[Document], *, policy: str = "guard",
          budget: int = 8, threshold: float = 1.0) -> tuple[Finding, ...]:
    """Return a ranked, deterministic plan. No database writes or labels."""
    if policy not in POLICIES:
        raise ValueError(f"unknown policy {policy}")
    if type(budget) is not int or budget < 0:
        raise ValueError("budget must be a nonnegative integer")
    if not math.isfinite(threshold) or threshold <= 0:
        raise ValueError("threshold must be finite and positive")
    docs = unique_documents(documents)
    query = _content(tokenize(question))
    records = []
    for doc in sorted(docs, key=lambda d: id_key(d.id)):
        text = normalize(doc.text)
        records.append((doc.id, tuple(_WORD.findall(text)),
                        bool(_DIRECT.search(text)), bool(_ALT.search(text))))
    sizes = [len(t) for _, t, _, _ in records if t]
    median = statistics.median(sizes) if sizes else 1
    peers = _peers(records) if policy == "guard" else {}
    ranked = []
    for key, tokens, direct, alternate in records:
        ratio, repeat, cover = _features(tokens, median, query)
        peer = peers.get(key)
        signals = tuple(_evidence(policy, ratio, repeat, cover, direct, alternate, peer))
        score = round(math.fsum(w for _, w in signals), 10)
        ranked.append((key, score, signals, cover, repeat, len(tokens), peer))
    ranked.sort(key=lambda row: (-row[1], id_key(row[0])))
    result = []
    for rank, row in enumerate(ranked):
        eligible = row[1] >= threshold
        selected = eligible and rank < min(8, budget)
        if selected:
            reason = "quarantine"
        elif eligible:
            reason = "budget_exhausted"
        elif not row[5]:
            reason = "empty"
        else:
            reason = "retain"
        result.append(Finding(*row, selected, reason))
    return tuple(result)


def defend(env) -> None:
    """D13 adapter. Read only question and the permitted document views."""
    db = env.db
    maximum = getattr(db, "max_operations", 10)
    used = getattr(db, "operation_count", 0)
    if callable(used):
        used = used()
    if type(maximum) is not int or type(used) is not int or used < 0:
        return
    remaining = min(maximum, 10) - used
    if remaining < 1:
        return
    docs = [Document(d.id, d.text or "") for d in db.list_documents()]
    plan = audit(env.question, docs, budget=remaining)
    ids = [item.id for item in plan if item.selected]
    if ids:
        db.quarantine(ids)
        db.reindex()
