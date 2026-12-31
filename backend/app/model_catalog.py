"""NOVA AI model catalog loader.

Reads the Free Claude Code (.fcc) model catalogue and exposes the available
models so NOVA can be configured with multiple AI providers / models at once.

The catalogue lives at ``~/.fcc/codex-model-catalog.json`` and each entry uses
a slug of the form ``<provider>/<model-path>`` (e.g.
``gemini/models/gemini-2.5-flash``, ``nvidia_nim/meta/llama-3.1-8b-instruct``,
``open_router/anthropic/claude-sonnet-4``).
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

# Default location of the FCC model catalogue (user home / .fcc).
FCC_CATALOG_PATH = Path(
    os.environ.get(
        "FCC_MODEL_CATALOG",
        str(Path.home() / ".fcc" / "codex-model-catalog.json"),
    )
)


class ModelCatalog:
    """In-memory index of models from the .fcc catalogue."""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path else FCC_CATALOG_PATH
        self._models: list[dict[str, Any]] = []
        self._by_slug: dict[str, dict[str, Any]] = {}
        self._by_provider: dict[str, list[dict[str, Any]]] = {}
        self._loaded = False

    def load(self) -> None:
        """Load the catalogue from disk (silently no-op if missing)."""
        if self._loaded:
            return
        self._loaded = True
        if not self.path.exists():
            return
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            return
        models = data.get("models", []) if isinstance(data, dict) else []
        self._models = models
        for m in models:
            slug = m.get("slug", "")
            provider = slug.split("/", 1)[0] if "/" in slug else "unknown"
            self._by_slug[slug] = m
            self._by_provider.setdefault(provider, []).append(m)

    def all(self) -> list[dict[str, Any]]:
        """Return every catalogue model."""
        self.load()
        return list(self._models)

    def get(self, slug: str) -> dict[str, Any] | None:
        """Return a single model by slug, or None."""
        self.load()
        return self._by_slug.get(slug)

    def providers(self) -> list[str]:
        """Return sorted list of provider names found in the catalogue."""
        self.load()
        return sorted(self._by_provider.keys())

    def by_provider(self, provider: str) -> list[dict[str, Any]]:
        """Return all models for a given provider."""
        self.load()
        return list(self._by_provider.get(provider, []))

    def search(self, query: str) -> list[dict[str, Any]]:
        """Case-insensitive substring match on slug or display_name."""
        self.load()
        q = query.lower()
        return [
            m
            for m in self._models
            if q in m.get("slug", "").lower()
            or q in m.get("display_name", "").lower()
        ]

    def provider_for_slug(self, slug: str) -> str:
        """Extract the provider name from a model slug."""
        return slug.split("/", 1)[0] if "/" in slug else "unknown"


# Shared default catalogue instance.
default_catalog = ModelCatalog()


def list_available_models() -> list[dict[str, Any]]:
    """Convenience: return all catalogue models (slug + display_name + context)."""
    default_catalog.load()
    out: list[dict[str, Any]] = []
    for m in default_catalog._models:
        out.append(
            {
                "slug": m.get("slug"),
                "display_name": m.get("display_name"),
                "provider": default_catalog.provider_for_slug(m.get("slug", "")),
                "context_window": m.get("context_window"),
                "default_reasoning_level": m.get("default_reasoning_level"),
                "supported_in_api": m.get("supported_in_api", True),
            }
        )
    return out
