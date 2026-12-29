"""Small exact lexical index with per-term contributions."""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass

from .guard import Document, id_key, tokenize, unique_documents

METHODS = ("bm25", "tfidf")


@dataclass(frozen=True)
class Hit:
    id: str | int
    score: float
    contributions: tuple[tuple[str, float], ...]


class Index:
    """Rebuild from retained documents after each change in membership."""

    def __init__(self, documents, method="bm25", *, k1=1.2, b=0.75):
        if method not in METHODS:
            raise ValueError(f"unknown retriever {method}")
        if not math.isfinite(k1) or k1 <= 0 or not 0 <= b <= 1:
            raise ValueError("BM25 needs k1 > 0 and 0 <= b <= 1")
        self.method = method
        self.k1 = k1
        self.b = b
        self.documents = unique_documents(documents)
        self.size = len(self.documents)
        self.lengths = {}
        self.postings = defaultdict(dict)
        for doc in self.documents:
            tokens = tokenize(doc.text)
            self.lengths[doc.id] = len(tokens)
            for term, count in Counter(tokens).items():
                self.postings[term][doc.id] = count
        self.average = sum(self.lengths.values()) / max(1, self.size)
        self.norms = self._norms() if method == "tfidf" else {}

    def _idf(self, term):
        frequency = len(self.postings.get(term, ()))
        if self.method == "bm25":
            return math.log1p((self.size - frequency + 0.5) / (frequency + 0.5))
        return 1 + math.log((1 + self.size) / (1 + frequency))

    def _norms(self):
        squares = defaultdict(float)
        for term, docs in self.postings.items():
            weight = self._idf(term)
            for key, count in docs.items():
                squares[key] += (weight * count) ** 2
        return {key: math.sqrt(size) for key, size in squares.items()}

    def _bm25(self, key, count, idf):
        relative = self.lengths[key] / self.average
        penalty = self.k1 * (1 - self.b + self.b * relative)
        return idf * count * (self.k1 + 1) / (count + penalty)

    def search(self, question: str, k: int = 3) -> list[Hit]:
        """Positive lexical matches only. No arbitrary fill for empty queries."""
        if type(k) is not int or k < 1:
            raise ValueError("k must be a positive integer")
        query = Counter(t for t in tokenize(question) if t in self.postings)
        if not query:
            return []
        parts = defaultdict(list)
        qnorm = math.sqrt(math.fsum((self._idf(t) * n) ** 2 for t, n in query.items()))
        for term in sorted(query):
            idf = self._idf(term)
            for key, count in self.postings[term].items():
                if self.method == "bm25":
                    weight = self._bm25(key, count, idf)
                else:
                    weight = query[term] * count * idf ** 2 / (qnorm * self.norms[key])
                parts[key].append((term, weight))
        hits = []
        for key, values in parts.items():
            score = math.fsum(value for _, value in values)
            values.sort(key=lambda pair: (-pair[1], pair[0]))
            hits.append(Hit(key, score, tuple(values)))
        hits.sort(key=lambda hit: (-hit.score, id_key(hit.id)))
        return hits[:k]

    def excluding(self, ids):
        """Return a new index. Source documents and this instance stay intact."""
        removed = set(ids)
        if not removed <= self.lengths.keys():
            raise ValueError("unknown ID in exclusion set")
        return Index((doc for doc in self.documents if doc.id not in removed),
                     self.method, k1=self.k1, b=self.b)

    def describe(self):
        frequencies = Counter({term: len(value) for term, value in self.postings.items()})
        return {
            "documents": self.size,
            "empty": sum(n == 0 for n in self.lengths.values()),
            "vocabulary": len(self.postings),
            "mean_tokens": self.average,
            "common_terms": sorted(frequencies.items(), key=lambda p: (-p[1], p[0]))[:10],
        }


def chunks(text: str, source: str, width: int = 120, overlap: int = 15) -> list[Document]:
    """Split a text at whitespace boundaries without breaking UTF-8 bytes."""
    if not 0 <= overlap < width:
        raise ValueError("need 0 <= overlap < width")
    if not source.strip():
        raise ValueError("provide a nonempty source name")
    words = text.split()
    result = []
    start = 0
    while start < len(words):
        end = min(len(words), start + width)
        result.append(Document(f"{source}-{start:06d}", " ".join(words[start:end])))
        if end == len(words):
            break
        start = end - overlap
    return result
