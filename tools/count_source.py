"""Count physical lines containing Python tokens, excluding docstring lines."""
import ast
import io
from pathlib import Path
import tokenize

ROOT = Path(__file__).resolve().parents[1]
IGNORED = {tokenize.ENCODING, tokenize.COMMENT, tokenize.ENDMARKER, tokenize.NL,
           tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT}


def count(path):
    src = path.read_text(encoding="utf8")
    tree = ast.parse(src)
    docstring_lines = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if ast.get_docstring(node, clean=False) is not None:
            doc = node.body[0]
            docstring_lines.update(range(doc.lineno, doc.end_lineno + 1))
    code = set()
    for token in tokenize.generate_tokens(io.StringIO(src).readline):
        if token.type not in IGNORED:
            code.update(range(token.start[0], token.end[0] + 1))
    lines = src.splitlines()
    return sum(bool(lines[n - 1].strip()) for n in code - docstring_lines)


if __name__ == "__main__":
    total = 0
    for folder in ("ragpk", "apps"):
        for path in sorted((ROOT / folder).glob("*.py")):
            size = count(path)
            total += size
            print(f"{size:5}  {path.relative_to(ROOT).as_posix()}")
    print(f"{total:5}  total (package and viewer only)")
