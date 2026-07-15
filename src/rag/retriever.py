"""Runtime RAG retriever over ChromaDB collections (architecture §2.2)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Sequence

import chromadb

from src.config import TOP_K, settings
from src.models.rag_metadata import RAGMetadata, RAGSource
from src.rag.chunker import Chunk
from src.rag.embedder import Embedder, EmbedderProtocol
from src.rag.ingest import COLLECTIONS, get_chroma_client
from src.storage.artifact_store import ArtifactStore

logger = logging.getLogger(__name__)


class Retriever:
    """Embed a query and return top-k chunks + RAGMetadata across collections."""

    def __init__(
        self,
        *,
        chroma_dir: Path | None = None,
        embedder: EmbedderProtocol | None = None,
        artifacts: ArtifactStore | None = None,
        client: chromadb.PersistentClient | None = None,
        default_k: int = TOP_K,
    ) -> None:
        settings.ensure_data_dirs()
        self._embedder = embedder or Embedder()
        self._artifacts = artifacts or ArtifactStore()
        self._client = client or get_chroma_client(chroma_dir)
        self.default_k = default_k
        self._warn_if_embedder_mismatch()

    def _warn_if_embedder_mismatch(self) -> None:
        """Warn when the runtime embedder differs from the one used at ingest."""
        manifest = self._artifacts.load_manifest() or {}
        indexed_model = manifest.get("embedder_model")
        runtime_model = getattr(self._embedder, "model_name", type(self._embedder).__name__)
        if indexed_model and runtime_model and indexed_model != runtime_model:
            logger.warning(
                "Embedder mismatch: index built with %r but retriever uses %r. "
                "Re-run scripts/ingest_knowledge.py with the same embedder.",
                indexed_model,
                runtime_model,
            )

    def retrieve(
        self,
        collections: list[str],
        query: str,
        k: int | None = None,
    ) -> tuple[list[Chunk], RAGMetadata]:
        """
        Similarity-search ``collections`` for ``query``.

        Returns empty chunks + ``chunks_retrieved=0`` when nothing matches
        (agents should fall back to parametric knowledge).
        """
        top_k = k if k is not None else self.default_k
        names = [c for c in collections if c]
        if not names:
            return [], self._empty_metadata([])

        try:
            vectors = self._embedder.embed([query])
            query_vec = vectors[0]
        except Exception:  # noqa: BLE001
            logger.exception("Query embedding failed")
            return [], self._empty_metadata(names)

        scored: list[tuple[float, Chunk]] = []
        for name in names:
            scored.extend(self._query_collection(name, query_vec, top_k))

        # Higher score is better (we convert distance → similarity)
        scored.sort(key=lambda item: item[0], reverse=True)
        top = scored[:top_k]

        chunks = [chunk for _, chunk in top]
        sources = [
            RAGSource(
                chunk_id=chunk.chunk_id,
                title=chunk.title,
                collection=chunk.collection or str(chunk.metadata.get("collection", "")),
                score=round(score, 4),
            )
            for score, chunk in top
        ]
        version = self._artifacts.get_knowledge_version() or ""
        meta = RAGMetadata(
            collections_queried=names,
            chunks_retrieved=len(chunks),
            knowledge_version=version,
            sources=sources,
        )
        return chunks, meta

    def _query_collection(
        self,
        name: str,
        query_vec: list[float],
        k: int,
    ) -> list[tuple[float, Chunk]]:
        try:
            coll = self._client.get_collection(name)
        except Exception:  # noqa: BLE001 — missing collection → no results
            logger.debug("Collection %s not found", name)
            return []

        if coll.count() == 0:
            return []

        n_results = min(k, coll.count())
        try:
            result = coll.query(
                query_embeddings=[query_vec],
                n_results=n_results,
                include=["documents", "metadatas", "distances"],
            )
        except Exception:  # noqa: BLE001
            logger.exception("Chroma query failed for collection=%s", name)
            return []

        ids = (result.get("ids") or [[]])[0]
        docs = (result.get("documents") or [[]])[0]
        metas = (result.get("metadatas") or [[]])[0]
        dists = (result.get("distances") or [[]])[0]

        out: list[tuple[float, Chunk]] = []
        for chunk_id, doc, meta, dist in zip(ids, docs, metas, dists, strict=False):
            if doc is None:
                continue
            metadata = dict(meta or {})
            metadata.setdefault("collection", name)
            # Cosine space: chroma distance is 1 - cosine_similarity
            distance = float(dist) if dist is not None else 1.0
            score = max(0.0, 1.0 - distance)
            out.append(
                (
                    score,
                    Chunk(chunk_id=str(chunk_id), text=str(doc), metadata=metadata),
                )
            )
        return out

    def _empty_metadata(self, collections: Sequence[str]) -> RAGMetadata:
        return RAGMetadata(
            collections_queried=list(collections),
            chunks_retrieved=0,
            knowledge_version=self._artifacts.get_knowledge_version() or "",
            sources=[],
        )

    def list_collections(self) -> list[str]:
        existing = {c.name for c in self._client.list_collections()}
        return [name for name in COLLECTIONS if name in existing]
