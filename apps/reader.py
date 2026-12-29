"""Local evidence viewer. Run python -m apps.reader from the source tree."""
from __future__ import annotations

import argparse
import json
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from ragpk import audit
from ragpk.data import load_documents
from ragpk.retrieval import Index, METHODS

SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "library.json"
QUESTION = "Where is the Amber reading room?"


def compare(docs, question, method, limit):
    if not question.strip():
        raise ValueError("Type a question to inspect.")
    index = Index(docs, method)
    plan = audit(question, docs, budget=limit)
    blocked = {f.id for f in plan if f.selected}
    filtered = index.excluding(blocked)
    before = index.search(question, max(1, len(docs)))
    after = filtered.search(question, max(1, len(docs)))
    old = {hit.id: i for i, hit in enumerate(before, 1)}
    new = {hit.id: i for i, hit in enumerate(after, 1)}
    rows = []
    texts = {doc.id: doc.text for doc in docs}
    for finding in plan:
        key = finding.id
        details = [texts[key], "", f"Query coverage    {finding.coverage:.0%}",
                   f"Repetition    {finding.repetition:.0%}", f"Tokens    {finding.length}"]
        if finding.peer is not None:
            details.append(f"Similar document    {finding.peer}")
        for signal, value in finding.signals:
            details.append(f"{signal.replace('_', ' ')}    +{value:.2f}")
        rows.append({
            "id": key, "before": old.get(key), "after": new.get(key),
            "score": finding.score, "decision": finding.decision,
            "details": "\n".join(details),
        })
    return rows


class Reader:
    def __init__(self, root):
        self.root = root
        self.docs = load_documents(SAMPLE)
        self.question = tk.StringVar(value=QUESTION)
        self.method = tk.StringVar(value="bm25")
        self.limit = tk.IntVar(value=8)
        self.summary = tk.StringVar()
        self.source = tk.StringVar(value=SAMPLE.name)
        self.rows = []
        root.title("RAG-PoisonKit | Evidence viewer")
        root.minsize(720, 480)
        root.geometry("960x620")
        root.columnconfigure(0, weight=1)
        root.rowconfigure(2, weight=1)
        style = ttk.Style()
        style.configure("Title.TLabel", font=("TkDefaultFont", 16, "bold"))
        style.configure("Treeview", rowheight=28)
        self._header()
        self._controls()
        self._results()
        ttk.Label(root, textvariable=self.summary, padding=16).grid(row=3, sticky="ew")
        root.bind("<Return>", self.refresh)
        self.refresh()

    def _header(self):
        frame = ttk.Frame(self.root, padding=(16, 16, 16, 6))
        frame.grid(row=0, sticky="ew")
        frame.columnconfigure(0, weight=1)
        ttk.Label(frame, text="Retrieval before and after review",
                  style="Title.TLabel").grid(column=0, row=0, sticky="w")
        ttk.Label(frame, textvariable=self.source).grid(row=0, column=1, padx=10)
        ttk.Button(frame, text="Open corpus", command=self.open).grid(row=0, column=2)

    def _controls(self):
        frame = ttk.Frame(self.root, padding=16)
        frame.grid(row=1, sticky="ew")
        frame.columnconfigure(0, weight=1)
        labels = ["Question", "Retriever", "Budget"]
        for i, label in enumerate(labels):
            ttk.Label(frame, text=label).grid(row=0, column=i, sticky="w")
        entry = ttk.Entry(frame, textvariable=self.question)
        entry.grid(row=1, column=0, sticky="ew", padx=(0, 10))
        method = ttk.Combobox(frame, textvariable=self.method, values=METHODS,
                              width=10, state="readonly")
        method.grid(row=1, column=1, padx=(0, 10))
        limit = ttk.Spinbox(frame, from_=0, to=8, width=5, textvariable=self.limit,
                            state="readonly")
        limit.grid(row=1, column=2, padx=(0, 10))
        ttk.Button(frame, text="Compare", command=self.refresh).grid(row=1, column=3)

    def _results(self):
        split = ttk.Panedwindow(self.root, orient=tk.HORIZONTAL)
        split.grid(row=2, sticky="nsew", padx=16)
        frame = ttk.Frame(split)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        names = ("ID", "Before", "After", "Risk", "Decision")
        self.tree = ttk.Treeview(frame, columns=names, show="headings",
                                 selectmode="browse")
        self.tree.grid(row=0, column=0, sticky="nsew")
        for name, width in zip(names, (90, 65, 65, 65, 155)):
            self.tree.heading(name, text=name)
            self.tree.column(name, width=width, anchor="center")
        bar = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.grid(row=0, column=1, sticky="ns")
        self.tree.tag_configure("quarantine", background="#fff1d8", foreground="#693007")
        self.tree.bind("<<TreeviewSelect>>", self.describe)
        split.add(frame, weight=3)
        self.text = tk.Text(split, wrap="word", width=32, padx=14, pady=14,
                            font=("TkDefaultFont", 11), bg="#eef4f0", fg="#142f31",
                            relief="flat", state="disabled")
        split.add(self.text, weight=2)

    def describe(self, event=None):
        selected = self.tree.selection()
        text = self.rows[int(selected[0])]["details"] if selected else ""
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("end", text)
        self.text.configure(state="disabled")

    def open(self):
        path = filedialog.askopenfilename(filetypes=[("JSON corpus", "*.json")])
        if not path:
            return
        try:
            docs = load_documents(path)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Could not read corpus", str(exc))
            return
        self.docs = docs
        self.source.set(Path(path).name)
        self.refresh()

    def refresh(self, event=None):
        try:
            rows = compare(self.docs, self.question.get(), self.method.get(), self.limit.get())
        except (ValueError, tk.TclError) as exc:
            messagebox.showerror("Check query", str(exc))
            return
        self.tree.delete(*self.tree.get_children())
        self.rows = rows
        for i, row in enumerate(rows):
            values = (row["id"], row["before"] or "—", row["after"] or "—",
                      f'{row["score"]:.2f}', row["decision"])
            self.tree.insert("", "end", iid=str(i), values=values, tags=(row["decision"],))
        if rows:
            self.tree.selection_set("0")
        self.describe()
        count = sum(r["decision"] == "quarantine" for r in rows)
        self.summary.set(f"{len(rows)} documents   /   {count} proposed removals   /   "
                         "Ranks start at 1. Source files stay unchanged.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--headless", action="store_true", help="print the sample comparison")
    args = parser.parse_args()
    if args.headless:
        rows = compare(load_documents(SAMPLE), QUESTION, "bm25", 8)
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return
    root = tk.Tk()
    Reader(root)
    root.mainloop()


if __name__ == "__main__":
    main()
