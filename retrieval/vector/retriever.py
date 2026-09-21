"""
retrieval/vector/retriever.py

Retrieves semantically relevant business knowledge for a question, backed
by a real embedding index (retrieval/vector/embeddings.py: TF-IDF -> SVD
-> cosine similarity), not keyword overlap. See embeddings.py for why this
approach was chosen over a hosted embedding API in this environment.

Audit fix history: the previous implementation candidly documented itself
as keyword-overlap ranking in a comment, but still reported
`"source": "vector"` to callers -- so any evidence-fusion / LLM consumer
had no way to tell it apart from real semantic search. This version is
real vector search end to end, and still reports the method explicitly in
every result so nothing downstream has to guess.

Corpus: approved business rules (graph_rag.business_rules.rules) plus a
retail data dictionary (graph_rag.business_rules.data_dictionary) -- i.e.
versioned semantic knowledge, not raw calculation tables (audit §19:
calculation values should come from structured retrieval, not vector
search).
"""
from __future__ import annotations

from typing import Any

from graph_rag import config
from graph_rag.business_rules.rules import get_approved_rules
from graph_rag.business_rules.data_dictionary import get_terms
from retrieval.vector.embeddings import EmbeddingIndex, VectorDocument

_INDEX_PATH = config.BASE_DIR / "storage" / "vector_index.pkl"


def _build_corpus() -> list[VectorDocument]:
    docs: list[VectorDocument] = []
    for rule in get_approved_rules():
        docs.append(VectorDocument(
            doc_id=f"rule:{rule.rule_id}",
            title=rule.rule_id.replace("_", " "),
            text=rule.description,
            metadata={"kind": "business_rule", "version": rule.version, "source_id": rule.full_id},
        ))
    for term in get_terms():
        docs.append(VectorDocument(
            doc_id=f"term:{term.term_id}",
            title=term.title,
            text=term.definition,
            metadata={"kind": "data_dictionary", "source_id": term.term_id},
        ))
    return docs


_index: EmbeddingIndex | None = None


def _get_index() -> EmbeddingIndex:
    """Module-level singleton: the corpus (business rules + data
    dictionary) is small and static per process, so fit once and reuse,
    persisting to disk so a restart doesn't have to refit either."""
    global _index
    if _index is not None:
        return _index
    idx = EmbeddingIndex(n_components=24, index_path=_INDEX_PATH)
    if not idx.load():
        idx.fit(_build_corpus())
    _index = idx
    return _index


class VectorRetriever:
    """
    Retrieves relevant business rules / data-dictionary entries for a
    question via real embedding similarity search.
    """

    def __init__(self, top_k: int = 3, min_score: float = 0.05) -> None:
        self.top_k = top_k
        self.min_score = min_score

    def retrieve(self, question: str, kind: str | None = None) -> dict[str, Any]:
        if not question or not question.strip():
            return {
                "source": "vector",
                "method": "tfidf_truncated_svd",
                "question": question,
                "documents": [],
                "status": "empty",
            }

        index = _get_index()
        documents = index.search(question, top_k=self.top_k, kind=kind, min_score=self.min_score)

        return {
            "source": "vector",
            "method": "tfidf_truncated_svd",
            "question": question,
            "documents": documents,
            "status": "live" if documents else "empty",
        }

    def index_info(self) -> dict[str, Any]:
        return _get_index().info()
