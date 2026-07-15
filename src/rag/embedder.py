"""Embedding service — sentence-transformers wrapper (architecture §2.2)."""

from __future__ import annotations

import logging
from typing import Protocol, Sequence

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
# all-MiniLM-L6-v2 output dimension
DEFAULT_DIM = 384


class EmbedderProtocol(Protocol):
    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...

    @property
    def dimension(self) -> int: ...


class Embedder:
    """Lazy-loading SentenceTransformer embedder (model cached after first load)."""

    _shared_model = None
    _shared_name: str | None = None

    def __init__(self, model_name: str = DEFAULT_MODEL) -> None:
        self.model_name = model_name
        self._dim = DEFAULT_DIM if "MiniLM-L6" in model_name else None

    def _load(self):
        if Embedder._shared_model is not None and Embedder._shared_name == self.model_name:
            return Embedder._shared_model
        logger.info("Loading embedding model %s (first call may download)", self.model_name)
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer(self.model_name)
        Embedder._shared_model = model
        Embedder._shared_name = self.model_name
        # Probe dimension once
        probe = model.encode(["dimension probe"], normalize_embeddings=True)
        self._dim = int(probe.shape[1])
        return model

    @property
    def dimension(self) -> int:
        if self._dim is None:
            self._load()
        assert self._dim is not None
        return self._dim

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._load()
        vectors = model.encode(
            list(texts),
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [v.tolist() for v in vectors]

    def embed_query(self, query: str) -> list[float]:
        return self.embed([query])[0]


class HashEmbedder:
    """Deterministic fake embedder for offline unit tests (no model download)."""

    def __init__(self, dimension: int = DEFAULT_DIM) -> None:
        self._dimension = dimension

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vectorize(t) for t in texts]

    def embed_query(self, query: str) -> list[float]:
        return self._vectorize(query)

    def _vectorize(self, text: str) -> list[float]:
        # Simple bag-of-chars hash projection — stable & fast for tests
        vec = [0.0] * self._dimension
        if not text:
            return vec
        for i, ch in enumerate(text.lower()):
            vec[i % self._dimension] += (ord(ch) % 31) / 31.0
        # L2 normalize
        norm = sum(v * v for v in vec) ** 0.5 or 1.0
        return [v / norm for v in vec]
