"""Artifact store — knowledge manifests, chunk metadata, knowledge_version."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.config import settings

logger = logging.getLogger(__name__)


class ArtifactStore:
    """Filesystem artifact store under `data/artifacts/`."""

    def __init__(self, artifacts_dir: Path | None = None) -> None:
        settings.ensure_data_dirs()
        self.artifacts_dir = Path(artifacts_dir) if artifacts_dir else settings.artifacts_dir
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)
        self._manifest_path = self.artifacts_dir / "knowledge_manifest.json"

    def save_manifest(self, manifest: dict[str, Any]) -> Path:
        """Write (or overwrite) the knowledge index build manifest."""
        payload = {
            **manifest,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        self._manifest_path.write_text(
            json.dumps(payload, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        return self._manifest_path

    def load_manifest(self) -> dict[str, Any] | None:
        if not self._manifest_path.exists():
            return None
        return json.loads(self._manifest_path.read_text(encoding="utf-8"))

    def get_knowledge_version(self) -> str | None:
        manifest = self.load_manifest()
        if not manifest:
            return None
        return manifest.get("knowledge_version")

    def set_knowledge_version(
        self,
        version: str,
        *,
        collections: list[str] | None = None,
        chunk_counts: dict[str, int] | None = None,
        extra: dict[str, Any] | None = None,
    ) -> Path:
        """Record a knowledge_version and optional build metadata."""
        manifest: dict[str, Any] = {
            "knowledge_version": version,
            "collections": collections or [],
            "chunk_counts": chunk_counts or {},
        }
        if extra:
            manifest.update(extra)
        return self.save_manifest(manifest)

    def write_json(self, name: str, data: Any) -> Path:
        """Write an arbitrary JSON artifact (e.g. ingested chunk dump)."""
        safe = name if name.endswith(".json") else f"{name}.json"
        path = self.artifacts_dir / safe
        path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
        return path

    def read_json(self, name: str) -> Any | None:
        safe = name if name.endswith(".json") else f"{name}.json"
        path = self.artifacts_dir / safe
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def list_artifacts(self) -> list[str]:
        return sorted(p.name for p in self.artifacts_dir.iterdir() if p.is_file())
