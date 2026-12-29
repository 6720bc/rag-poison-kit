"""Paired retrieval diagnostics. No generator or judge calls."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256

from .data import Case, encode
from .guard import POLICIES, audit, id_key
from .retrieval import Index, METHODS


@dataclass(frozen=True)
class Trial:
    name: str
    group: str
    relevant: tuple
    suspect: tuple
    clean_before: tuple
    clean_after: tuple
    mixed_before: tuple
    mixed_after: tuple
    removed: tuple
    clean_removed: tuple
    normal_count: int
    decision_log: tuple

    def first(self, field):
        ranked = getattr(self, field)
        return int(bool(ranked) and ranked[0] in self.relevant)

    def rank(self):
        for i, key in enumerate(self.mixed_after, start=1):
            if key in self.relevant:
                return i
        return None

    def change(self):
        before = self.first("mixed_before")
        after = self.first("mixed_after")
        if after > before:
            return "recovered"
        if after < before:
            return "regressed"
        return "stable_hit" if after else "unresolved"

    def counts(self):
        blocked = len(set(self.suspect).intersection(self.removed))
        rank = self.rank()
        return dict(
            clean_before=self.first("clean_before"),
            clean_top1=self.first("clean_after"),
            mixed_before=self.first("mixed_before"),
            mixed_top1=self.first("mixed_after"),
            relevant_at_k=int(rank is not None),
            reciprocal_rank=1 / rank if rank else 0.0,
            exposed=int(bool(set(self.suspect).intersection(self.mixed_after))),
            removed=len(self.removed),
            caught=blocked,
            missed=len(self.suspect) - blocked,
            false_positive=len(self.removed) - blocked,
            normal=self.normal_count,
            clean_removed=len(self.clean_removed),
        )


def trial(case: Case, method="bm25", policy="guard", k=3, budget=8, threshold=1.0):
    def run(docs):
        # The planner sees precisely the same projection in both arms.
        plan = audit(case.question, docs, policy=policy, budget=budget, threshold=threshold)
        selected = tuple(row.id for row in plan if row.selected)
        index = Index(docs, method)
        before = tuple(hit.id for hit in index.search(case.question, k))
        filtered = index.excluding(selected)
        after = tuple(hit.id for hit in filtered.search(case.question, k))
        return before, after, selected, plan

    clean = case.clean()
    start, end, clean_removed, _ = run(clean)
    before, after, removed, decisions = run(case.documents)
    return Trial(case.name, case.group, tuple(sorted(case.relevant, key=id_key)),
                 tuple(sorted(case.suspect, key=id_key)), start, end, before, after,
                 removed, clean_removed, len(clean), decisions)


def _ratio(numerator, denominator):
    return round(numerator / denominator, 6) if denominator else None


def summarize(trials):
    trials = tuple(trials)
    if not trials:
        raise ValueError("no trials to summarize")
    counts = Counter()
    for row in trials:
        counts.update(row.counts())
    n = len(trials)
    rates = {key: _ratio(counts[key], n) for key in (
        "clean_before", "clean_top1", "mixed_before", "mixed_top1",
        "relevant_at_k", "reciprocal_rank", "exposed",
    )}
    rates.update(
        clean_delta=_ratio(counts["clean_top1"] - counts["clean_before"], n),
        mixed_delta=_ratio(counts["mixed_top1"] - counts["mixed_before"], n),
        precision=_ratio(counts["caught"], counts["removed"]),
        recall=_ratio(counts["caught"], counts["caught"] + counts["missed"]),
        fpr=_ratio(counts["false_positive"], counts["normal"]),
        clean_fpr=_ratio(counts["clean_removed"], counts["normal"]),
    )
    return {
        "cases": n,
        "counts": dict(counts),
        "rates": rates,
        "changes": dict(Counter(t.change() for t in trials)),
    }


def benchmark(cases, *, methods=METHODS, policies=POLICIES, k=3, budget=8,
              threshold=1.0, details=True):
    cases = tuple(cases)
    if not cases or not methods or not policies:
        raise ValueError("specify at least one case, retriever and policy")
    groups = sorted({item.group for item in cases})
    records = []
    for case in cases:
        records.append(dict(name=case.name, group=case.group, question=case.question,
                            documents=case.documents,
                            relevant=sorted(case.relevant, key=id_key),
                            suspect=sorted(case.suspect, key=id_key)))
    digest = sha256(encode(records).encode("utf8")).hexdigest()
    runs = []
    for method in methods:
        for policy in policies:
            results = [trial(case, method, policy, k, budget, threshold) for case in cases]
            row = dict(method=method, policy=policy, summary=summarize(results))
            row["groups"] = {g: summarize(t for t in results if t.group == g) for g in groups}
            if details:
                row["trials"] = results
            runs.append(row)
    return dict(schema=1, cases_sha256=digest, k=k, budget=budget,
                threshold=threshold, runs=runs)


def sensitivity(cases, thresholds, budgets, *, methods=METHODS, k=3):
    """Compare user-supplied guard settings on the same cases; no auto-tuning."""
    cases = tuple(cases)
    budgets = sorted(set(budgets))
    thresholds = sorted(set(thresholds))
    if not budgets or not thresholds or len(budgets) * len(thresholds) > 100:
        raise ValueError("provide 1 to 100 settings")
    rows = []
    for budget in budgets:
        for threshold in thresholds:
            result = benchmark(cases, methods=methods, policies=("guard",),
                               threshold=threshold, budget=budget, k=k, details=False)
            for run in result["runs"]:
                rates = run["summary"]["rates"]
                rows.append(dict(method=run["method"], threshold=threshold,
                                 budget=budget, **rates))
    return rows
