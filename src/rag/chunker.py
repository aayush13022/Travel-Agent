"""Document chunking with overlap and metadata (architecture §2.2)."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.config import CHUNK_OVERLAP, CHUNK_SIZE


@dataclass
class Chunk:
    """A single indexed knowledge chunk."""

    chunk_id: str
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def title(self) -> str:
        return str(self.metadata.get("title") or self.metadata.get("source") or self.chunk_id)

    @property
    def collection(self) -> str:
        return str(self.metadata.get("collection") or "")


def tokenize(text: str) -> list[str]:
    """
    Approximate tokens for chunk sizing.

    Uses a ~4-characters-per-token heuristic (common MVP estimate) rather than
    raw whitespace words, so chunk_size≈500 better matches LLM context budgets.
    """
    cleaned = re.sub(r"\s+", " ", text.strip())
    if not cleaned:
        return []
    # Pack ~4 chars into each pseudo-token, preserving word boundaries when possible
    words = cleaned.split(" ")
    tokens: list[str] = []
    buf = ""
    for word in words:
        candidate = f"{buf} {word}".strip() if buf else word
        if len(candidate) <= 4:
            buf = candidate
            continue
        if buf:
            tokens.append(buf)
        # Long words: split into 4-char slices
        if len(word) > 4:
            for i in range(0, len(word), 4):
                tokens.append(word[i : i + 4])
            buf = ""
        else:
            buf = word
    if buf:
        tokens.append(buf)
    return tokens


def detokenize(tokens: list[str]) -> str:
    # Re-join; slices from long words may need no space — keep simple space join
    # and normalize doubles.
    return re.sub(r"\s+", " ", " ".join(tokens)).strip()


def chunk_text(
    text: str,
    *,
    chunk_size: int = CHUNK_SIZE,
    overlap: int = CHUNK_OVERLAP,
    metadata: dict[str, Any] | None = None,
    id_prefix: str = "chunk",
) -> list[Chunk]:
    """
    Split ``text`` into overlapping chunks of ~``chunk_size`` tokens.

    ``overlap`` tokens are shared between consecutive chunks.
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be >= 0 and < chunk_size")

    meta = dict(metadata or {})
    tokens = tokenize(text)
    if not tokens:
        return []

    chunks: list[Chunk] = []
    step = chunk_size - overlap
    index = 0
    start = 0
    while start < len(tokens):
        end = min(start + chunk_size, len(tokens))
        piece = detokenize(tokens[start:end])
        digest = hashlib.sha1(piece.encode("utf-8")).hexdigest()[:8]
        chunk_id = f"{id_prefix}_{index:03d}_{digest}"
        chunk_meta = {
            **meta,
            "chunk_index": index,
            "token_count": end - start,
        }
        chunks.append(Chunk(chunk_id=chunk_id, text=piece, metadata=chunk_meta))
        index += 1
        if end >= len(tokens):
            break
        start += step
    return chunks


def chunk_file(
    path: Path,
    *,
    collection: str,
    chunk_size: int = CHUNK_SIZE,
    overlap: int = CHUNK_OVERLAP,
    extra_metadata: dict[str, Any] | None = None,
) -> list[Chunk]:
    """Load a markdown/JSON/text file and chunk it with source metadata."""
    path = Path(path)
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return []

    city = _infer_city(path, text)
    category = _infer_category(collection, path)
    title = path.stem.replace("_", " ").replace("-", " ").title()
    prefix = f"{collection[:4]}_{path.stem}"[:40]

    metadata: dict[str, Any] = {
        "collection": collection,
        "source": str(path.name),
        "source_path": str(path),
        "title": title,
        "city": city or "",
        "category": category,
    }
    if extra_metadata:
        metadata.update(extra_metadata)

    return chunk_text(
        text,
        chunk_size=chunk_size,
        overlap=overlap,
        metadata=metadata,
        id_prefix=prefix,
    )


def _infer_city(path: Path, text: str) -> str | None:
    stem = path.stem.lower()
    known = ("tokyo", "kyoto", "osaka", "japan")
    for city in known:
        if city in stem:
            return city.title() if city != "japan" else "Japan"
    # light front-matter / heading sniff
    for line in text.splitlines()[:20]:
        lower = line.lower()
        for city in known:
            if city in lower:
                return city.title() if city != "japan" else "Japan"
    return None


def _infer_category(collection: str, path: Path) -> str:
    stem = path.stem.lower()
    for cat in ("temple", "food", "nightlife", "adventure", "hotel", "transit", "budget"):
        if cat in stem:
            return cat
    return collection
