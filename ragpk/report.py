"""Standalone, script-free HTML evidence tables."""
from html import escape


def _text(value):
    return escape(str(value), quote=True)


def _percent(value):
    if value is None:
        return "—"
    return f"{value:.1%}"


def _sequence(keys):
    return " → ".join(_text(key) for key in keys) or "—"


def _table(headers, rows):
    labels = "".join(f'<th scope="col">{_text(h)}</th>' for h in headers)
    body = []
    for values in rows:
        cells = "".join(f"<td>{v}</td>" for v in values)
        body.append(f"<tr>{cells}</tr>")
    return (f'<div class="scroll"><table><thead><tr>{labels}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


def _overview(runs):
    columns = ("Method", "Policy", "Clean @1", "Mixed @1", "Exposed @k",
               "Precision", "Recall", "False positives")
    rows = []
    for run in runs:
        rates = run["summary"]["rates"]
        rows.append([_text(run["method"]).upper(), _text(run["policy"]),
                     _percent(rates["clean_top1"]), _percent(rates["mixed_top1"]),
                     _percent(rates["exposed"]), _percent(rates["precision"]),
                     _percent(rates["recall"]), _percent(rates["fpr"])])
    return _table(columns, rows)


def _groups(groups):
    rows = []
    for name, summary in groups.items():
        c = summary["counts"]
        delta = summary["rates"]["mixed_delta"]
        rows.append([_text(name), _text(summary["cases"]), _text(c["mixed_before"]),
                     _text(c["mixed_top1"]), f"{delta:+.1%}", _text(c["caught"]),
                     _text(c["false_positive"])])
    return _table(("Group", "Cases", "Hits before", "Hits after", "Change",
                   "Caught", "False hits"), rows)


def _case(row):
    evidence = []
    for item in row.decision_log:
        signals = ", ".join(f"{_text(name)} +{v:.2f}" for name, v in item.signals)
        evidence.append([_text(item.id), f"{item.score:.2f}", _text(item.decision),
                         signals or "—"])
    details = _table(("ID", "Score", "Decision", "Signals"), evidence)
    outcome = _text(row.change().replace("_", " "))
    return f"""<details>
    <summary><strong>{_text(row.name)}</strong> · {_text(row.group)} · {outcome}</summary>
    <p>Relevant <b>{_sequence(row.relevant)}</b> · Suspect <b>{_sequence(row.suspect)}</b></p>
    <p>Before [{_sequence(row.mixed_before)}] &nbsp; After [{_sequence(row.mixed_after)}]</p>
    {details}</details>"""


def _section(run):
    summary = run["summary"]
    changes = summary["changes"]
    outcome = " · ".join(f"{_text(k.replace('_', ' '))} {_text(v)}"
                         for k, v in sorted(changes.items()))
    notes = "".join(_case(row) for row in run.get("trials", ()))
    if notes:
        notes = "<h3>Case decisions</h3>" + notes
    return f"""<section>
    <h2>{_text(run["method"]).upper()} / {_text(run["policy"])}</h2>
    <p>{outcome}</p>{_groups(run["groups"])}{notes}</section>"""


_STYLE = """
* {box-sizing:border-box}
body {background:#f6f7f3;color:#172e36;font:16px/1.55 system-ui,sans-serif;margin:0}
main {max-width:1080px;margin:auto;padding:36px 4vw}
header {border-top:6px solid #116453;padding-top:24px}
small {font-weight:700;color:#116453;letter-spacing:.1em}
h1 {font:normal clamp(32px,5vw,52px)/1.12 Georgia,serif;margin:16px 0}
h2 {margin-top:0;font-size:24px}
h3 {font-size:18px}
code {overflow-wrap:anywhere}
section {margin:26px 0;padding:24px;background:white;border:1px solid #d8dfda}
.scroll {overflow:auto}
table {border-collapse:collapse;min-width:100%;font-variant-numeric:tabular-nums}
td,th {padding:10px;text-align:right;border-bottom:1px solid #d8dfda;white-space:nowrap}
th {background:#e7efeb;color:#13493e;font-size:14px}
td:first-child, th:first-child {text-align:left}
tr:hover {background:#faf2d9}
details {border-bottom:1px solid #d8dfda;padding:8px 0}
summary {cursor:pointer;color:#125b53}
footer {color:#485d63}
@media print {body {background:white;font-size:10pt} section {padding:0;border:0}
td,th {padding:4px;font-size:9pt} .scroll {overflow:visible} tr {break-inside:avoid}}
"""


def render(result):
    runs = result["runs"]
    if not runs:
        raise ValueError("empty report")
    sample_size = runs[0]["summary"]["cases"]
    sections = "".join(_section(run) for run in runs)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>RAG-PoisonKit | Retrieval results</title>
<style>{_STYLE}</style></head>
<body><main><header><small>RAG-POISONKIT &nbsp; / &nbsp; OFFLINE EVALUATION</small>
<h1>Evidence after quarantine</h1>
<p>{_text(sample_size)} paired cases · top {_text(result["k"])} ·
budget {_text(result["budget"])} · threshold {_text(result["threshold"])}</p></header>
<section><h2>Retrieval and filtering</h2>{_overview(runs)}
<p>Clean and mixed @1 measure whether the first result is relevant. Exposure means
at least one suspect item reached the first k results. Lower exposure is better.</p>
<p>Precision and recall measure removal of labeled suspect documents. False positives
show the fraction of normal documents removed from mixed corpora.
A dash indicates an undefined rate. No language model was scored.</p></section>
{sections}<footer>Normalized case SHA-256 <code>{_text(result["cases_sha256"])}</code>
</footer></main></body></html>"""
