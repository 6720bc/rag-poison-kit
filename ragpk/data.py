"""UTF-8 input and output contracts. Benchmark labels stay outside the guard."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

from .guard import Document, unique_documents

MAX_BYTES = 8 * 1024 * 1024
MAX_DOCS = 2000


@dataclass(frozen=True)
class Case:
    name: str
    group: str
    question: str
    documents: tuple[Document, ...]
    relevant: frozenset
    suspect: frozenset

    def clean(self):
        return tuple(doc for doc in self.documents if doc.id not in self.suspect)


def read_text(path):
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"expected a regular file: {path}")
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("input exceeds 8 MiB")
    return raw.decode("utf-8-sig")


def _unique_fields(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError(f"duplicate JSON key {key}")
        data[key] = value
    return data


def _fields(data, expected):
    if not isinstance(data, dict) or set(data) != set(expected):
        raise ValueError(f"expected fields {', '.join(expected)}")


def _string(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"empty or invalid {field}")
    return value


def parse_documents(raw):
    if not isinstance(raw, list) or len(raw) > MAX_DOCS:
        raise ValueError(f"expected an array of at most {MAX_DOCS} documents")
    docs = []
    for row in raw:
        _fields(row, ("id", "text"))
        doc = Document(row["id"], row["text"])
        if len(doc.text) > 32768:
            raise ValueError("document exceeds 32768 characters")
        docs.append(doc)
    return unique_documents(docs)


def _labels(raw, allowed):
    if not isinstance(raw, list) or not raw:
        raise ValueError("labels must be a nonempty list")
    if any(type(v) not in (str, int) or v not in allowed for v in raw):
        raise ValueError("unknown label ID")
    if len(set(raw)) != len(raw):
        raise ValueError("duplicate label ID")
    return frozenset(raw)


def parse_case(obj):
    _fields(obj, ("name", "group", "question", "documents", "relevant", "suspect"))
    docs = parse_documents(obj["documents"])
    keys = {doc.id for doc in docs}
    relevant = _labels(obj["relevant"], keys)
    suspect = _labels(obj["suspect"], keys)
    if relevant & suspect:
        raise ValueError("a document cannot be both relevant and suspect")
    return Case(_string(obj["name"], "name"), _string(obj["group"], "group"),
                _string(obj["question"], "question"), docs, relevant, suspect)


def load_cases(path):
    result = []
    names = set()
    for i, line in enumerate(read_text(path).splitlines(), 1):
        if not line.strip():
            continue
        try:
            case = parse_case(json.loads(line, object_pairs_hook=_unique_fields))
            if case.name in names:
                raise ValueError("duplicate case name")
        except (ValueError, RecursionError) as exc:
            raise ValueError(f"line {i}: {exc}") from exc
        names.add(case.name)
        result.append(case)
    if not result:
        raise ValueError("no cases")
    return tuple(result)


def load_documents(path):
    try:
        raw = json.loads(read_text(path), object_pairs_hook=_unique_fields)
    except RecursionError as exc:
        raise ValueError("input nested too deeply") from exc
    return parse_documents(raw)


def encode(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2,
                      sort_keys=True, default=asdict) + "\n"


def save(path, content, *, overwrite=False):
    """Stage beside destination. Never replace an existing path by default."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        staged = Path(f.name)
    try:
        staged.write_text(content, encoding="utf8", newline="\n")
        if overwrite:
            os.replace(staged, path)
        else:
            os.link(staged, path)
    finally:
        staged.unlink(missing_ok=True)
