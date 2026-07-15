"""Central configuration for TravelAgent.

Loads `.env` via python-dotenv and exposes typed settings, paths, and constants.
Data directories are created on first access. GROQ_API_KEY is only required when
LLM features are used (call `settings.require_groq_api_key()`).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Repo root = parent of `src/`
ROOT_DIR = Path(__file__).resolve().parent.parent

load_dotenv(ROOT_DIR / ".env")

# RAG / orchestration constants (architecture §2.2, §5.3)
TOP_K: int = 5
CHUNK_SIZE: int = 500
CHUNK_OVERLAP: int = 50
MAX_REVISIONS: int = 2


@dataclass(frozen=True)
class Settings:
    """Typed application settings loaded from the environment."""

    groq_api_key: str
    groq_model_orchestrator: str
    groq_model_fast: str
    groq_max_retries: int
    groq_timeout_seconds: int

    root_dir: Path
    data_dir: Path
    chroma_dir: Path
    runs_db: Path
    trips_db: Path
    knowledge_dir: Path
    artifacts_dir: Path

    top_k: int = TOP_K
    chunk_size: int = CHUNK_SIZE
    chunk_overlap: int = CHUNK_OVERLAP
    max_revisions: int = MAX_REVISIONS

    def require_groq_api_key(self) -> str:
        """Return the Groq API key or fail fast with a clear message."""
        if not self.groq_api_key:
            raise RuntimeError(
                "GROQ_API_KEY is missing. Copy .env.example to .env and set "
                "GROQ_API_KEY before using LLM features."
            )
        return self.groq_api_key

    def ensure_data_dirs(self) -> None:
        """Create data directories if they do not already exist."""
        for path in (
            self.data_dir,
            self.chroma_dir,
            self.knowledge_dir,
            self.artifacts_dir,
            self.knowledge_dir / "destinations",
            self.knowledge_dir / "logistics",
            self.knowledge_dir / "budget",
            self.knowledge_dir / "hidden_gems",
            self.knowledge_dir / "reviews_snippets",
        ):
            path.mkdir(parents=True, exist_ok=True)


def _load_settings() -> Settings:
    data_dir = ROOT_DIR / "data"
    return Settings(
        groq_api_key=os.getenv("GROQ_API_KEY", "").strip(),
        groq_model_orchestrator=os.getenv(
            "GROQ_MODEL_ORCHESTRATOR", "llama-3.3-70b-versatile"
        ),
        groq_model_fast=os.getenv("GROQ_MODEL_FAST", "llama-3.1-8b-instant"),
        groq_max_retries=int(os.getenv("GROQ_MAX_RETRIES", "3")),
        groq_timeout_seconds=int(os.getenv("GROQ_TIMEOUT_SECONDS", "30")),
        root_dir=ROOT_DIR,
        data_dir=data_dir,
        chroma_dir=data_dir / "chroma",
        runs_db=data_dir / "runs.db",
        trips_db=data_dir / "trips.db",
        knowledge_dir=data_dir / "knowledge",
        artifacts_dir=data_dir / "artifacts",
    )


# Data dirs are created lazily via Settings.ensure_data_dirs() on first
# storage / path access — not as an import side effect.
settings: Settings = _load_settings()


def reload_settings() -> Settings:
    """Re-read `.env` and refresh the module-level ``settings`` object."""
    global settings
    load_dotenv(ROOT_DIR / ".env", override=True)
    settings = _load_settings()
    return settings
