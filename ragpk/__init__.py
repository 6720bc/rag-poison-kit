"""Local retrieval and evidence inspection for RAG corpora."""
from .guard import Document, Finding, audit, defend

__all__ = ["Document", "Finding", "audit", "defend"]
__version__ = "0.1.0"
