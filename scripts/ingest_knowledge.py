#!/usr/bin/env python3
"""Offline RAG indexing CLI.

Usage:
  .venv/bin/python scripts/ingest_knowledge.py
  .venv/bin/python scripts/ingest_knowledge.py --version 2026-07-13-v1
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.rag.ingest import COLLECTIONS, ingest_all  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingest travel knowledge into ChromaDB")
    parser.add_argument(
        "--version",
        default=None,
        help="knowledge_version tag (default: YYYY-MM-DD-v1)",
    )
    parser.add_argument(
        "--collection",
        action="append",
        dest="collections",
        help="Limit to one or more collections (repeatable)",
    )
    parser.add_argument(
        "--knowledge-dir",
        type=Path,
        default=None,
        help="Override data/knowledge path",
    )
    parser.add_argument(
        "--chroma-dir",
        type=Path,
        default=None,
        help="Override data/chroma path",
    )
    args = parser.parse_args(argv)

    collections = args.collections or list(COLLECTIONS)
    result = ingest_all(
        knowledge_dir=args.knowledge_dir,
        chroma_dir=args.chroma_dir,
        knowledge_version=args.version,
        collections=collections,
    )
    print(f"knowledge_version: {result.knowledge_version}")
    print(f"total_chunks: {result.total_chunks}")
    for name, count in result.chunk_counts.items():
        print(f"  {name}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
