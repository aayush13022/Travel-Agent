"""Knowledge ingestion pipeline: load → chunk → embed → ChromaDB index."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Sequence

import chromadb
from chromadb.api.models.Collection import Collection

from src.config import CHUNK_OVERLAP, CHUNK_SIZE, settings
from src.rag.chunker import Chunk, chunk_file
from src.rag.embedder import Embedder, EmbedderProtocol
from src.storage.artifact_store import ArtifactStore

logger = logging.getLogger(__name__)

COLLECTIONS: tuple[str, ...] = (
    "destinations",
    "hidden_gems",
    "logistics",
    "budget",
    "reviews_snippets",
)

SUPPORTED_SUFFIXES = {".md", ".markdown", ".txt", ".json"}


@dataclass
class IngestResult:
    knowledge_version: str
    chunk_counts: dict[str, int]
    collections: list[str]
    total_chunks: int


def get_chroma_client(persist_dir: Path | None = None) -> chromadb.PersistentClient:
    settings.ensure_data_dirs()
    path = Path(persist_dir) if persist_dir else settings.chroma_dir
    path.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(path))


def get_or_create_collection(client: chromadb.PersistentClient, name: str) -> Collection:
    return client.get_or_create_collection(
        name=name,
        metadata={"hnsw:space": "cosine"},
    )


def load_documents(knowledge_dir: Path, collection: str) -> list[Path]:
    folder = knowledge_dir / collection
    if not folder.exists():
        return []
    files = [
        p
        for p in sorted(folder.rglob("*"))
        if p.is_file() and p.suffix.lower() in SUPPORTED_SUFFIXES and p.name != ".gitkeep"
    ]
    return files


def documents_to_chunks(
    files: Sequence[Path],
    *,
    collection: str,
    chunk_size: int = CHUNK_SIZE,
    overlap: int = CHUNK_OVERLAP,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in files:
        chunks.extend(
            chunk_file(
                path,
                collection=collection,
                chunk_size=chunk_size,
                overlap=overlap,
            )
        )
    return chunks


def index_chunks(
    collection: Collection,
    chunks: Sequence[Chunk],
    embedder: EmbedderProtocol,
    *,
    batch_size: int = 64,
) -> int:
    if not chunks:
        return 0
    # Clear existing docs for a clean rebuild of this collection
    existing = collection.count()
    if existing:
        # Chroma has no truncate; delete by ids in pages if needed.
        # For MVP rebuild we delete the collection externally in ingest_all.
        pass

    total = 0
    for i in range(0, len(chunks), batch_size):
        batch = list(chunks[i : i + batch_size])
        embeddings = embedder.embed([c.text for c in batch])
        collection.upsert(
            ids=[c.chunk_id for c in batch],
            documents=[c.text for c in batch],
            embeddings=embeddings,
            metadatas=[_chroma_metadata(c) for c in batch],
        )
        total += len(batch)
    return total


def _chroma_metadata(chunk: Chunk) -> dict:
    # Chroma metadata values must be str|int|float|bool
    meta: dict = {}
    for key, value in chunk.metadata.items():
        if value is None:
            continue
        if isinstance(value, (str, int, float, bool)):
            meta[key] = value
        else:
            meta[key] = str(value)
    meta.setdefault("collection", chunk.collection)
    meta.setdefault("title", chunk.title)
    return meta


def ingest_collection(
    collection_name: str,
    *,
    knowledge_dir: Path | None = None,
    chroma_dir: Path | None = None,
    embedder: EmbedderProtocol | None = None,
    chunk_size: int = CHUNK_SIZE,
    overlap: int = CHUNK_OVERLAP,
    client: chromadb.PersistentClient | None = None,
) -> int:
    """Ingest one knowledge collection; returns chunk count indexed."""
    settings.ensure_data_dirs()
    kdir = Path(knowledge_dir) if knowledge_dir else settings.knowledge_dir
    emb = embedder or Embedder()
    chroma = client or get_chroma_client(chroma_dir)

    # Rebuild collection cleanly
    try:
        chroma.delete_collection(collection_name)
    except Exception:  # noqa: BLE001 — collection may not exist yet
        pass
    coll = get_or_create_collection(chroma, collection_name)

    files = load_documents(kdir, collection_name)
    chunks = documents_to_chunks(
        files, collection=collection_name, chunk_size=chunk_size, overlap=overlap
    )
    count = index_chunks(coll, chunks, emb)
    logger.info(
        "Ingested collection=%s files=%s chunks=%s",
        collection_name,
        len(files),
        count,
    )
    return count


def ingest_all(
    *,
    knowledge_dir: Path | None = None,
    chroma_dir: Path | None = None,
    artifacts_dir: Path | None = None,
    embedder: EmbedderProtocol | None = None,
    knowledge_version: str | None = None,
    collections: Sequence[str] | None = None,
) -> IngestResult:
    """Run the full offline ingestion pipeline and write a knowledge_version manifest."""
    settings.ensure_data_dirs()
    version = knowledge_version or f"{date.today().isoformat()}-v1"
    names = list(collections or COLLECTIONS)
    emb = embedder or Embedder()
    client = get_chroma_client(chroma_dir)

    chunk_counts: dict[str, int] = {}
    for name in names:
        chunk_counts[name] = ingest_collection(
            name,
            knowledge_dir=knowledge_dir,
            chroma_dir=chroma_dir,
            embedder=emb,
            client=client,
        )

    artifacts = ArtifactStore(artifacts_dir=artifacts_dir)
    artifacts.set_knowledge_version(
        version,
        collections=names,
        chunk_counts=chunk_counts,
        extra={"embedder_model": getattr(emb, "model_name", type(emb).__name__)},
    )
    # Optional chunk dump for debugging
    artifacts.write_json(
        "ingest_summary",
        {"knowledge_version": version, "chunk_counts": chunk_counts},
    )

    total = sum(chunk_counts.values())
    return IngestResult(
        knowledge_version=version,
        chunk_counts=chunk_counts,
        collections=names,
        total_chunks=total,
    )
