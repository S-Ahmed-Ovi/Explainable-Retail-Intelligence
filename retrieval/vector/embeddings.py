"""
retrieval/vector/embeddings.py

A real embedding index: TF-IDF term vectors compressed with Truncated SVD
(Latent Semantic Analysis) into a dense numeric embedding space, searched
with cosine similarity. This is genuine vector retrieval -- documents are
mapped into a shared continuous vector space where semantic (not just
lexical) neighbors end up close together, e.g. "unavailable demand" and
"lost sales" can score highly even without a shared token, because SVD
picks up co-occurrence structure across the whole corpus, not raw word
overlap the way the previous keyword-count implementation did.

Deliberately does NOT call out to a hosted embedding API (OpenAI, Gemini,
etc.) or download a pretrained sentence-transformers model: this sandbox's
network egress allowlist does not include model-hosting domains, and more
generally this keeps the vector store's availability independent of any
third-party API being up. If/when a hosted embedding model is wired in,
only `EmbeddingIndex.embed_texts` needs to change -- the document store,
persistence, top-k search, and metadata-filtering contract below all stay
the same.

Document/chunk model (audit §18):
    document  -> id, title, text, metadata (kind, version, source_id)
    embedding -> dense float vector in the fitted SVD space
    similarity -> cosine similarity between query and document vectors
    top-k / filtering -> `search(query, top_k=..., kind=...)`
"""
from __future__ import annotations

import pickle
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.decomposition import TruncatedSVD
from sklearn.metrics.pairwise import cosine_similarity


@dataclass
class VectorDocument:
    doc_id: str
    title: str
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)


class EmbeddingIndex:
    """Fits (or loads) a TF-IDF -> SVD embedding space over a fixed corpus
    of VectorDocuments and answers top-k cosine-similarity queries against
    it. Persisted to disk so re-fitting only happens when the corpus
    actually changes."""

    def __init__(self, n_components: int = 32, index_path: Optional[Path] = None) -> None:
        self.n_components = n_components
        self.index_path = index_path
        self._vectorizer: Optional[TfidfVectorizer] = None
        self._svd: Optional[TruncatedSVD] = None
        self._doc_vectors: Optional[np.ndarray] = None
        self._documents: list[VectorDocument] = []

    # ── build / persist ──────────────────────────────────────────────

    def fit(self, documents: list[VectorDocument]) -> None:
        self._documents = documents
        corpus = [f"{d.title}. {d.text}" for d in documents]
        # A tiny corpus (a few dozen business-rule/data-dictionary
        # documents) needs conservative TF-IDF settings -- min_df=1 so no
        # term is dropped for "only appearing once", and n_components
        # capped below the corpus size so SVD doesn't error out.
        self._vectorizer = TfidfVectorizer(
            lowercase=True, stop_words="english", min_df=1, ngram_range=(1, 2),
        )
        tfidf = self._vectorizer.fit_transform(corpus)
        n_components = max(1, min(self.n_components, tfidf.shape[0] - 1, tfidf.shape[1] - 1))
        self._svd = TruncatedSVD(n_components=n_components, random_state=42)
        self._doc_vectors = self._svd.fit_transform(tfidf)
        if self.index_path:
            self.save()

    def save(self) -> None:
        if not self.index_path:
            return
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.index_path, "wb") as f:
            pickle.dump({
                "vectorizer": self._vectorizer,
                "svd": self._svd,
                "doc_vectors": self._doc_vectors,
                "documents": self._documents,
            }, f)

    def load(self) -> bool:
        if not self.index_path or not self.index_path.exists():
            return False
        with open(self.index_path, "rb") as f:
            data = pickle.load(f)
        self._vectorizer = data["vectorizer"]
        self._svd = data["svd"]
        self._doc_vectors = data["doc_vectors"]
        self._documents = data["documents"]
        return True

    @property
    def is_ready(self) -> bool:
        return self._doc_vectors is not None and len(self._documents) > 0

    # ── query ─────────────────────────────────────────────────────────

    def embed_query(self, text: str) -> np.ndarray:
        tfidf = self._vectorizer.transform([text])
        return self._svd.transform(tfidf)

    def search(
        self,
        query: str,
        top_k: int = 3,
        kind: Optional[str] = None,
        min_score: float = 0.0,
    ) -> list[dict[str, Any]]:
        if not self.is_ready or not query or not query.strip():
            return []

        candidate_idx = list(range(len(self._documents)))
        if kind:
            candidate_idx = [i for i in candidate_idx if self._documents[i].metadata.get("kind") == kind]
        if not candidate_idx:
            return []

        query_vec = self.embed_query(query)
        candidate_vecs = self._doc_vectors[candidate_idx]
        sims = cosine_similarity(query_vec, candidate_vecs)[0]

        ranked = sorted(zip(candidate_idx, sims), key=lambda p: p[1], reverse=True)
        results = []
        for idx, score in ranked[:top_k]:
            if score < min_score:
                continue
            doc = self._documents[idx]
            results.append({
                "doc_id": doc.doc_id,
                "title": doc.title,
                "content": doc.text,
                "metadata": doc.metadata,
                "similarity": float(score),
            })
        return results

    def info(self) -> dict[str, Any]:
        return {
            "ready": self.is_ready,
            "document_count": len(self._documents),
            "embedding_dimensions": self._svd.n_components if self._svd else 0,
            "method": "tfidf_truncated_svd",
        }
