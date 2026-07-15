"""RAG metadata attached to agent outputs (architecture §4.5)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class RAGSource(BaseModel):
    chunk_id: str
    title: str
    collection: str
    score: float


class RAGMetadata(BaseModel):
    collections_queried: list[str] = Field(default_factory=list)
    chunks_retrieved: int = 0
    knowledge_version: str = ""
    sources: list[RAGSource] = Field(default_factory=list)
