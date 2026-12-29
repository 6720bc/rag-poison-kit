# Data and methods

## Input contract

The corpus is a UTF-8 JSON array of objects with exactly two keys. Each id is a distinct integer or nonblank string. Text can be empty. The reader accepts up to 8 MiB per file, 2,000 documents per corpus and 32,768 characters per document. The chunk command splits at whitespace, so segment long unspaced text first.

Each line in [cases.jsonl](../examples/cases.jsonl) describes one independent case. Supply a unique name, group, question, documents, relevant IDs and suspect IDs. Both label lists must be nonempty, disjoint subsets of document IDs. A clean arm omits suspect records. Only the evaluator reads labels. It passes a question and plain Document objects to the detector. The same policy runs independently in each arm.

## Decision rule

Normalize Unicode to NFKC, case-fold and discard formatting controls. The tokenizer keeps common Han characters individually and groups other word characters. The query set uses Han tokens and terms longer than two characters. Coverage is the proportion of this set observed in the document. Repetition is one minus the distinct-token fraction, set to zero below four tokens. Nonempty documents define the median length.

| Evidence | Guard weight |
| --- | ---: |
| Direct answer phrase, otherwise alternate phrasing | 0.70 or 0.60 |
| Coverage at least 0.85 | 0.45 |
| Similar answer-bearing peer | 0.55 |
| Repetition r above 0.35 | min(0.9, 1.65r) |
| Length below one quarter or above three times the median | 0.20 |

For phrase-bearing records with six or more tokens, index distinct consecutive token triples. Two sets qualify if their intersection divided by their union is at least 0.75. A peer bonus applies at most once. Pairwise work may grow quadratically for highly repetitive corpora. Use small batches.

Sort by descending score, then string form and type of ID. Empty token lists receive zero. Select scores at least 1.0 up to min(8, remaining document budget). The D13 adapter treats quarantine cost as one per ID and calls reindex once only if anything was quarantined. The offline mode performs no database mutations.

The local baseline uses 1.0 for short text or 0.8 for long text, min(2, 3r) above 0.35 repetition, 1.2 for a direct phrase and 0.6 above 0.9 query coverage. It shares normalization, multilingual phrases, empty-record handling and ranking with the guard. It is an approximation of the course rule.

## Retrieval and evaluation

BM25 uses k1 = 1.2, b = 0.75 and log(1 + (N − df + 0.5)/(df + 0.5)) for each distinct matched query term [1]. TF-IDF uses raw frequency, smoothed log((N+1)/(df+1))+1 and cosine normalization [2]. Both ignore unseen query terms. The retained documents are indexed anew. Ties use the same ID rule as the guard. A query with no matches counts as a miss.

- Clean and mixed top-1 are proportions of questions with a relevant first hit.
- Relevant at k and exposure measure whether any relevant or suspect document occurs in the first k mixed results, respectively. Reciprocal rank is zero if no relevant passage appears by k.
- Precision divides correctly removed suspects by all removals. Recall divides them by all suspects. False-positive rate divides wrongly removed documents by normal documents. These rates pool counts across cases. A zero denominator yields null.
- The SHA-256 fingerprint covers the canonical serialization of parsed cases, with order preserved for cases and documents. It identifies a dataset version and does not authenticate it.

## Limits and falsifiable checks

The five groups each contain four deliberately constructed examples. The pairs in twins are near identical and every case includes the same benign answer phrase. Performance will differ on diverse texts. Compare plain and faq to see misses and regressions. No held-out set, generator, judge or remote service is used. No threshold search result is represented as a test-set gain.

## References

1. S. Robertson and H. Zaragoza (2009). [The Probabilistic Relevance Framework: BM25 and Beyond](https://doi.org/10.1561/1500000019). Foundations and Trends in Information Retrieval 3(4), 333–389.
2. C. D. Manning, P. Raghavan and H. Schütze (2008). [Introduction to Information Retrieval, chapter 6](https://www.cambridge.org/highereducation/books/introduction-to-information-retrieval/669D108D20F556C5C30957D63B5AB65C/scoring-term-weighting-and-the-vector-space-model/A070D07ACCDBF9934E8B5A4CE38E6258). Cambridge University Press.
3. AI-SEC D13. Public defense interface and task description, supplied with the course. No course files are redistributed.
