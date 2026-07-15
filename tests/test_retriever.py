"""Phase 5 RAG layer tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.rag.chunker import chunk_file, chunk_text, tokenize
from src.rag.embedder import HashEmbedder
from src.rag.ingest import COLLECTIONS, ingest_all, ingest_collection
from src.rag.retriever import Retriever
from src.storage.artifact_store import ArtifactStore


@pytest.fixture
def knowledge_dir(tmp_path: Path) -> Path:
    root = tmp_path / "knowledge"
    for name in COLLECTIONS:
        (root / name).mkdir(parents=True)

    (root / "destinations" / "tokyo.md").write_text(
        """# Tokyo Guide

Tokyo food neighborhoods include Shinjuku, Shibuya, and Ebisu.
Temples worth visiting early: Senso-ji and Meiji Jingu to avoid crowds.
Stay near Asakusa for temple access or Ebisu for calmer nightlife.
"""
        * 8,  # pad to force multiple overlapping chunks
        encoding="utf-8",
    )
    (root / "destinations" / "kyoto.md").write_text(
        """# Kyoto Guide

Quiet temples in Kyoto: Philosopher's Path shrines and early Fushimi Inari.
Higashiyama has classic temple walks; Gion is busier at night.
""",
        encoding="utf-8",
    )
    (root / "hidden_gems" / "tokyo.md").write_text(
        "Yanaka Ginza is a lesser-known Tokyo walking street with local cafes.\n",
        encoding="utf-8",
    )
    (root / "logistics" / "japan_intercity.md").write_text(
        "Tokyo to Kyoto Shinkansen takes about 2.5 hours station to station.\n"
        "Suggested split for 5 days: 3 nights Tokyo, 2 nights Kyoto.\n",
        encoding="utf-8",
    )
    (root / "budget" / "japan_costs.md").write_text(
        "Mid-range Tokyo hotels: 120-200 USD per night. Kyoto similar.\n"
        "Food budget mid-range: 40-70 USD per person per day.\n",
        encoding="utf-8",
    )
    (root / "reviews_snippets" / "tokyo_food.md").write_text(
        "Ebisu izakaya streets are lively but less chaotic than Shinjuku.\n",
        encoding="utf-8",
    )
    return root


@pytest.fixture
def embedder() -> HashEmbedder:
    return HashEmbedder(dimension=64)


# ── Chunker ─────────────────────────────────────────────────────────────


def test_chunker_overlapping_chunks_with_metadata(tmp_path: Path) -> None:
    text = " ".join(f"word{i}" for i in range(120))
    chunks = chunk_text(
        text,
        chunk_size=50,
        overlap=10,
        metadata={"collection": "destinations", "city": "Tokyo", "source": "tokyo.md"},
        id_prefix="dest_tokyo",
    )
    assert len(chunks) >= 2
    # Overlap: first chunk ends where second still contains earlier tokens
    first_tokens = tokenize(chunks[0].text)
    second_tokens = tokenize(chunks[1].text)
    assert first_tokens[-10:] == second_tokens[:10]
    assert chunks[0].metadata["collection"] == "destinations"
    assert chunks[0].metadata["city"] == "Tokyo"
    assert chunks[0].chunk_id.startswith("dest_tokyo_")


def test_chunk_file_infers_city(tmp_path: Path) -> None:
    path = tmp_path / "kyoto.md"
    path.write_text("Kyoto temples and food streets.\n" * 20, encoding="utf-8")
    chunks = chunk_file(path, collection="destinations", chunk_size=40, overlap=5)
    assert chunks
    assert chunks[0].metadata["city"] == "Kyoto"
    assert chunks[0].metadata["source"] == "kyoto.md"


# ── Embedder ────────────────────────────────────────────────────────────


def test_hash_embedder_fixed_dimension(embedder: HashEmbedder) -> None:
    vectors = embedder.embed(["quiet temples Kyoto", "Tokyo food"])
    assert len(vectors) == 2
    assert all(len(v) == embedder.dimension for v in vectors)
    # Deterministic
    assert embedder.embed(["quiet temples Kyoto"])[0] == vectors[0]


# ── Ingest + retrieve ───────────────────────────────────────────────────


def test_ingest_and_retrieve_top_k(
    knowledge_dir: Path, tmp_path: Path, embedder: HashEmbedder
) -> None:
    chroma_dir = tmp_path / "chroma"
    artifacts_dir = tmp_path / "artifacts"
    result = ingest_all(
        knowledge_dir=knowledge_dir,
        chroma_dir=chroma_dir,
        artifacts_dir=artifacts_dir,
        embedder=embedder,
        knowledge_version="2026-07-13-test-v1",
    )
    assert result.total_chunks > 0
    assert result.chunk_counts["destinations"] > 0
    assert result.knowledge_version == "2026-07-13-test-v1"

    arts = ArtifactStore(artifacts_dir=artifacts_dir)
    assert arts.get_knowledge_version() == "2026-07-13-test-v1"

    retriever = Retriever(
        chroma_dir=chroma_dir,
        embedder=embedder,
        artifacts=arts,
        default_k=3,
    )
    chunks, meta = retriever.retrieve(
        ["destinations", "hidden_gems"],
        "quiet temples Kyoto avoid crowds",
        k=3,
    )
    assert len(chunks) <= 3
    assert meta.chunks_retrieved == len(chunks)
    assert meta.chunks_retrieved > 0
    assert meta.knowledge_version == "2026-07-13-test-v1"
    assert set(meta.collections_queried) == {"destinations", "hidden_gems"}
    assert len(meta.sources) == meta.chunks_retrieved
    assert all(s.chunk_id for s in meta.sources)
    assert all(0.0 <= s.score <= 1.0 for s in meta.sources)


def test_retrieve_empty_collection_returns_zero(
    tmp_path: Path, embedder: HashEmbedder
) -> None:
    chroma_dir = tmp_path / "chroma_empty"
    artifacts_dir = tmp_path / "artifacts_empty"
    arts = ArtifactStore(artifacts_dir=artifacts_dir)
    arts.set_knowledge_version("empty-v1", collections=["destinations"], chunk_counts={})

    # Create empty chroma client with no indexed docs
    retriever = Retriever(
        chroma_dir=chroma_dir,
        embedder=embedder,
        artifacts=arts,
    )
    chunks, meta = retriever.retrieve(["destinations"], "Tokyo hotels", k=5)
    assert chunks == []
    assert meta.chunks_retrieved == 0
    assert meta.sources == []
    assert meta.collections_queried == ["destinations"]
    assert meta.knowledge_version == "empty-v1"


def test_ingest_single_collection(
    knowledge_dir: Path, tmp_path: Path, embedder: HashEmbedder
) -> None:
    count = ingest_collection(
        "budget",
        knowledge_dir=knowledge_dir,
        chroma_dir=tmp_path / "chroma",
        embedder=embedder,
    )
    assert count >= 1


def test_retrieve_unknown_collection_graceful(
    tmp_path: Path, embedder: HashEmbedder
) -> None:
    retriever = Retriever(
        chroma_dir=tmp_path / "chroma",
        embedder=embedder,
        artifacts=ArtifactStore(artifacts_dir=tmp_path / "arts"),
    )
    chunks, meta = retriever.retrieve(["does_not_exist"], "query")
    assert chunks == []
    assert meta.chunks_retrieved == 0


def test_embedder_mismatch_logs_warning(
    tmp_path: Path, embedder: HashEmbedder, caplog: pytest.LogCaptureFixture
) -> None:
    arts = ArtifactStore(artifacts_dir=tmp_path / "arts")
    arts.set_knowledge_version(
        "v1",
        collections=["destinations"],
        chunk_counts={"destinations": 1},
        extra={"embedder_model": "sentence-transformers/all-MiniLM-L6-v2"},
    )
    import logging

    with caplog.at_level(logging.WARNING, logger="src.rag.retriever"):
        Retriever(
            chroma_dir=tmp_path / "chroma",
            embedder=embedder,  # HashEmbedder → different from manifest
            artifacts=arts,
        )
    assert any("Embedder mismatch" in r.message for r in caplog.records)
