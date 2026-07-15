"""Phase 6 knowledge seeding acceptance checks."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.config import ROOT_DIR, settings
from src.rag.embedder import HashEmbedder
from src.rag.ingest import COLLECTIONS, ingest_all
from src.rag.retriever import Retriever
from src.storage.artifact_store import ArtifactStore

KNOWLEDGE = ROOT_DIR / "data" / "knowledge"

REQUIRED_FILES = [
    "destinations/tokyo.md",
    "destinations/kyoto.md",
    "hidden_gems/tokyo.md",
    "hidden_gems/kyoto.md",
    "logistics/japan_intercity.md",
    "logistics/tokyo_transit.md",
    "logistics/kyoto_transit.md",
    "budget/japan_costs.md",
    "reviews_snippets/tokyo_food_nightlife.md",
    "reviews_snippets/kyoto_food_temples.md",
]


def test_seed_files_exist_and_nonempty() -> None:
    for rel in REQUIRED_FILES:
        path = KNOWLEDGE / rel
        assert path.exists(), f"missing {rel}"
        assert path.stat().st_size > 200, f"too thin: {rel}"


def test_ingest_seeded_knowledge_and_sanity_query(tmp_path: Path) -> None:
    """Index seeded docs (hash embedder) and query quiet Kyoto temples."""
    chroma_dir = tmp_path / "chroma"
    artifacts_dir = tmp_path / "artifacts"
    embedder = HashEmbedder(dimension=64)

    result = ingest_all(
        knowledge_dir=KNOWLEDGE,
        chroma_dir=chroma_dir,
        artifacts_dir=artifacts_dir,
        embedder=embedder,
        knowledge_version="2026-07-13-seed-v1",
    )
    assert result.total_chunks > 0
    for name in COLLECTIONS:
        assert result.chunk_counts.get(name, 0) >= 1, f"{name} should have chunks"

    arts = ArtifactStore(artifacts_dir=artifacts_dir)
    assert arts.get_knowledge_version() == "2026-07-13-seed-v1"

    retriever = Retriever(
        chroma_dir=chroma_dir,
        embedder=embedder,
        artifacts=arts,
        default_k=5,
    )
    chunks, meta = retriever.retrieve(
        ["destinations", "hidden_gems"],
        "quiet temples Kyoto",
        k=5,
    )
    assert meta.chunks_retrieved > 0
    assert meta.knowledge_version == "2026-07-13-seed-v1"
    # At least one hit should reference Kyoto content
    blob = " ".join(c.text for c in chunks).lower()
    assert "kyoto" in blob or any(
        "kyoto" in str(c.metadata.get("city", "")).lower() for c in chunks
    )
    assert all(s.score >= 0 for s in meta.sources)
