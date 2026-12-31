"""AI provider abstraction for NOVA.

Supports multiple AI providers:
- NVIDIA NIM (OpenAI-compatible)
- OpenAI
- Anthropic
- Groq (OpenAI-compatible)
- Gemini (Google Generative Language)
- Cohere
- OpenRouter (OpenAI-compatible)
- SambaNova (OpenAI-compatible)
- SiliconFlow (OpenAI-compatible)
- ZAI (OpenAI-compatible)
- Local (offline, rule-based only)
"""

from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from typing import Any

import httpx

from .model_catalog import default_catalog


class AIProvider(ABC):
    """Abstract base class for AI providers."""

    @property
    @abstractmethod
    def enabled(self) -> bool:
        """Return True if the provider is configured and ready."""
        pass

    @abstractmethod
    async def explain_metrics(
        self,
        metrics: dict[str, Any],
        findings: list[dict[str, str]],
    ) -> str:
        """Generate an explanation of system metrics and findings."""
        pass

    @abstractmethod
    async def close(self) -> None:
        """Clean up asynchronous resources."""
        pass


class NVIDIAProvider(AIProvider):
    """NVIDIA NIM / build.nvidia.com OpenAI-compatible provider."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
    ) -> None:
        self.api_key = api_key or os.environ.get("NVIDIA_API_KEY", "")
        self.base_url = (base_url or "https://integrate.api.nvidia.com/v1").rstrip("/")
        self.model = model or "meta/llama-3.1-8b-instruct"
        self._client = httpx.AsyncClient(timeout=60.0)

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    async def explain_metrics(
        self,
        metrics: dict[str, Any],
        findings: list[dict[str, str]],
    ) -> str:
        if not self.enabled:
            return "NVIDIA AI is not configured. Set NVIDIA_API_KEY in .env and enable ai_enabled."

        system_prompt = (
            "You are NOVA, an intelligent system observability assistant. "
            "You receive live system metrics (CPU, memory, disk, processes) and "
            "rule-based diagnostic findings. Explain what is happening in plain, "
            "concise language. Do not claim certainty you do not have. "
            "If values look concerning, say so and suggest a concrete next step. "
            "Keep answers under 120 words."
        )

        user_prompt = (
            f"System metrics:\n{json.dumps(metrics, indent=2)}\n\n"
            f"Diagnostic findings:\n{json.dumps(findings, indent=2)}\n\n"
            "Explain the current system health and any action the user should take."
        )

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.3,
            "max_tokens": 256,
        }

        try:
            resp = await self._client.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"].strip()
        except httpx.HTTPStatusError as exc:
            return f"NVIDIA AI error (HTTP {exc.response.status_code}): {exc.response.text[:200]}"
        except Exception as exc:
            return f"NVIDIA AI error: {exc}"

    async def close(self) -> None:
        await self._client.aclose()


class OpenAIProvider(AIProvider):
    """OpenAI API provider."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
    ) -> None:
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self.base_url = (base_url or "https://api.openai.com/v1").rstrip("/")
        self.model = model or "gpt-4o-mini"
        self._client = httpx.AsyncClient(timeout=60.0)

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    async def explain_metrics(
        self,
        metrics: dict[str, Any],
        findings: list[dict[str, str]],
    ) -> str:
        if not self.enabled:
            return "OpenAI is not configured. Set OPENAI_API_KEY in .env and enable ai_enabled."

        system_prompt = (
            "You are NOVA, an intelligent system observability assistant. "
            "You receive live system metrics (CPU, memory, disk, processes) and "
            "rule-based diagnostic findings. Explain what is happening in plain, "
            "concise language. Do not claim certainty you do not have. "
            "If values look concerning, say so and suggest a concrete next step. "
            "Keep answers under 120 words."
        )

        user_prompt = (
            f"System metrics:\n{json.dumps(metrics, indent=2)}\n\n"
            f"Diagnostic findings:\n{json.dumps(findings, indent=2)}\n\n"
            "Explain the current system health and any action the user should take."
        )

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.3,
            "max_tokens": 256,
        }

        try:
            resp = await self._client.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"].strip()
        except httpx.HTTPStatusError as exc:
            return f"OpenAI error (HTTP {exc.response.status_code}): {exc.response.text[:200]}"
        except Exception as exc:
            return f"OpenAI error: {exc}"

    async def close(self) -> None:
        await self._client.aclose()


class AnthropicProvider(AIProvider):
    """Anthropic Claude API provider."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
    ) -> None:
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        self.base_url = (base_url or "https://api.anthropic.com/v1").rstrip("/")
        self.model = model or "claude-3-haiku-20240307"
        self._client = httpx.AsyncClient(timeout=60.0)

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    async def explain_metrics(
        self,
        metrics: dict[str, Any],
        findings: list[dict[str, str]],
    ) -> str:
        if not self.enabled:
            return "Anthropic is not configured. Set ANTHROPIC_API_KEY in .env and enable ai_enabled."

        system_prompt = (
            "You are NOVA, an intelligent system observability assistant. "
            "You receive live system metrics (CPU, memory, disk, processes) and "
            "rule-based diagnostic findings. Explain what is happening in plain, "
            "concise language. Do not claim certainty you do not have. "
            "If values look concerning, say so and suggest a concrete next step. "
            "Keep answers under 120 words."
        )

        user_prompt = (
            f"System metrics:\n{json.dumps(metrics, indent=2)}\n\n"
            f"Diagnostic findings:\n{json.dumps(findings, indent=2)}\n\n"
            "Explain the current system health and any action the user should take."
        )

        payload = {
            "model": self.model,
            "max_tokens": 256,
            "temperature": 0.3,
            "system": system_prompt,
            "messages": [
                {"role": "user", "content": user_prompt},
            ],
        }

        try:
            resp = await self._client.post(
                f"{self.base_url}/messages",
                headers={
                    "x-api-key": self.api_key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            return data["content"][0]["text"].strip()
        except httpx.HTTPStatusError as exc:
            return f"Anthropic error (HTTP {exc.response.status_code}): {exc.response.text[:200]}"
        except Exception as exc:
            return f"Anthropic error: {exc}"

    async def close(self) -> None:
        await self._client.aclose()


class LocalProvider(AIProvider):
    """Local/offline provider - returns rule-based summary without external API."""

    def __init__(self) -> None:
        pass

    @property
    def enabled(self) -> bool:
        return True  # Always available

    async def explain_metrics(
        self,
        metrics: dict[str, Any],
        findings: list[dict[str, str]],
    ) -> str:
        # Generate a summary from rule-based findings
        if not findings:
            return "System appears nominal. No diagnostic findings available."

        critical = [f for f in findings if f.get("severity") == "critical"]
        warning = [f for f in findings if f.get("severity") == "warning"]
        info = [f for f in findings if f.get("severity") == "info"]

        parts = []
        if critical:
            parts.append(f"CRITICAL: {len(critical)} issue(s) - " + "; ".join(f["title"] for f in critical[:2]))
        if warning:
            parts.append(f"WARNING: {len(warning)} issue(s) - " + "; ".join(f["title"] for f in warning[:2]))
        if info and not critical and not warning:
            parts.append("System nominal: " + info[0].get("explanation", ""))

        if not parts:
            return "System status unclear."

        summary = " | ".join(parts)
        cpu = metrics.get("cpu_percent")
        mem = metrics.get("memory_percent")
        disk = metrics.get("disk_percent")
        if cpu is not None or mem is not None or disk is not None:
            summary += f" (CPU: {cpu}%, Mem: {mem}%, Disk: {disk}%)"
        return summary

    async def close(self) -> None:
        pass


# ---------------------------------------------------------------------------
# OpenAI-compatible providers (Groq, OpenRouter, SambaNova, SiliconFlow, ZAI)
# ---------------------------------------------------------------------------


class OpenAICompatibleProvider(AIProvider):
    """Base class for providers that expose an OpenAI-compatible /chat/completions endpoint."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        provider_name: str = "OpenAI-compatible",
    ) -> None:
        self.api_key = api_key or ""
        self.base_url = (base_url or "").rstrip("/")
        self.model = model or ""
        self.provider_name = provider_name
        self._client = httpx.AsyncClient(timeout=60.0)

    @property
    def enabled(self) -> bool:
        return bool(self.api_key) and bool(self.base_url) and bool(self.model)

    async def explain_metrics(
        self,
        metrics: dict[str, Any],
        findings: list[dict[str, str]],
    ) -> str:
        if not self.enabled:
            return (
                f"{self.provider_name} is not configured. "
                "Set the provider API key and model in NOVA config."
            )

        system_prompt = (
            "You are NOVA, an intelligent system observability assistant. "
            "You receive live system metrics (CPU, memory, disk, processes) and "
            "rule-based diagnostic findings. Explain what is happening in plain, "
            "concise language. Do not claim certainty you do not have. "
            "If values look concerning, say so and suggest a concrete next step. "
            "Keep answers under 120 words."
        )

        user_prompt = (
            f"System metrics:\n{json.dumps(metrics, indent=2)}\n\n"
            f"Diagnostic findings:\n{json.dumps(findings, indent=2)}\n\n"
            "Explain the current system health and any action the user should take."
        )

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.3,
            "max_tokens": 256,
        }

        try:
            resp = await self._client.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"].strip()
        except httpx.HTTPStatusError as exc:
            return f"{self.provider_name} error (HTTP {exc.response.status_code}): {exc.response.text[:200]}"
        except Exception as exc:
            return f"{self.provider_name} error: {exc}"

    async def close(self) -> None:
        await self._client.aclose()


class GroqProvider(OpenAICompatibleProvider):
    """Groq API (OpenAI-compatible)."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
    ) -> None:
        super().__init__(
            api_key=api_key or os.environ.get("GROQ_API_KEY", ""),
            base_url=base_url or "https://api.groq.com/openai/v1",
            model=model or "llama-3.3-70b-versatile",
            provider_name="Groq",
        )


class OpenRouterProvider(OpenAICompatibleProvider):
    """OpenRouter API (OpenAI-compatible)."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
    ) -> None:
        super().__init__(
            api_key=api_key or os.environ.get("OPENROUTER_API_KEY", ""),
            base_url=base_url or "https://openrouter.ai/api/v1",
            model=model or "anthropic/claude-sonnet-4",
            provider_name="OpenRouter",
        )


class SambaNovaProvider(OpenAICompatibleProvider):
    """SambaNova API (OpenAI-compatible)."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
    ) -> None:
        super().__init__(
            api_key=api_key or os.environ.get("SAMBANOVA_API_KEY", ""),
            base_url=base_url or "https://api.sambanova.ai/v1",
            model=model or "Meta-Llama-3.1-8B-Instruct",
            provider_name="SambaNova",
        )


class SiliconFlowProvider(OpenAICompatibleProvider):
    """SiliconFlow API (OpenAI-compatible)."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
    ) -> None:
        super().__init__(
            api_key=api_key or os.environ.get("SILICONFLOW_API_KEY", ""),
            base_url=base_url or "https://api.siliconflow.cn/v1",
            model=model or "Qwen/Qwen2.5-7B-Instruct",
            provider_name="SiliconFlow",
        )


class ZAIProvider(OpenAICompatibleProvider):
    """ZAI API (OpenAI-compatible)."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
    ) -> None:
        super().__init__(
            api_key=api_key or os.environ.get("ZAI_API_KEY", ""),
            base_url=base_url or "https://api.z.ai/api/paas/v4",
            model=model or "glm-4.5",
            provider_name="ZAI",
        )


# ---------------------------------------------------------------------------
# Gemini (Google Generative Language API - not OpenAI-compatible)
# ---------------------------------------------------------------------------


class GeminiProvider(AIProvider):
    """Google Gemini API provider."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
    ) -> None:
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY", "")
        self.base_url = (base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
        self.model = model or "gemini-2.5-flash"
        self._client = httpx.AsyncClient(timeout=60.0)

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    async def explain_metrics(
        self,
        metrics: dict[str, Any],
        findings: list[dict[str, str]],
    ) -> str:
        if not self.enabled:
            return "Gemini is not configured. Set GEMINI_API_KEY in .env and enable ai_enabled."

        system_prompt = (
            "You are NOVA, an intelligent system observability assistant. "
            "You receive live system metrics (CPU, memory, disk, processes) and "
            "rule-based diagnostic findings. Explain what is happening in plain, "
            "concise language. Do not claim certainty you do not have. "
            "If values look concerning, say so and suggest a concrete next step. "
            "Keep answers under 120 words."
        )

        user_prompt = (
            f"System metrics:\n{json.dumps(metrics, indent=2)}\n\n"
            f"Diagnostic findings:\n{json.dumps(findings, indent=2)}\n\n"
            "Explain the current system health and any action the user should take."
        )

        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": system_prompt + "\n\n" + user_prompt}
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0.3,
                "maxOutputTokens": 256,
            },
        }

        try:
            resp = await self._client.post(
                f"{self.base_url}/models/{self.model}:generateContent",
                headers={
                    "Content-Type": "application/json",
                    # Gemini v1beta uses the API key as a query parameter or x-goog-api-key header.
                },
                params={"key": self.api_key},
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            return data["candidates"][0]["content"]["parts"][0]["text"].strip()
        except httpx.HTTPStatusError as exc:
            return f"Gemini error (HTTP {exc.response.status_code}): {exc.response.text[:200]}"
        except Exception as exc:
            return f"Gemini error: {exc}"

    async def close(self) -> None:
        await self._client.aclose()


# ---------------------------------------------------------------------------
# Cohere
# ---------------------------------------------------------------------------


class CohereProvider(AIProvider):
    """Cohere API provider (chat endpoint)."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
    ) -> None:
        self.api_key = api_key or os.environ.get("COHERE_API_KEY", "")
        self.base_url = (base_url or "https://api.cohere.ai/v1").rstrip("/")
        self.model = model or "command-a-03-2025"
        self._client = httpx.AsyncClient(timeout=60.0)

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    async def explain_metrics(
        self,
        metrics: dict[str, Any],
        findings: list[dict[str, str]],
    ) -> str:
        if not self.enabled:
            return "Cohere is not configured. Set COHERE_API_KEY in .env and enable ai_enabled."

        prompt = (
            "You are NOVA, an intelligent system observability assistant. "
            "Explain the following system metrics and diagnostic findings in plain, "
            "concise language. Keep answers under 120 words.\n\n"
            f"System metrics:\n{json.dumps(metrics, indent=2)}\n\n"
            f"Diagnostic findings:\n{json.dumps(findings, indent=2)}\n\n"
            "Explain the current system health and any action the user should take."
        )

        payload = {
            "model": self.model,
            "message": prompt,
            "temperature": 0.3,
            "max_tokens": 256,
        }

        try:
            resp = await self._client.post(
                f"{self.base_url}/chat",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            return data.get("text", "").strip()
        except httpx.HTTPStatusError as exc:
            return f"Cohere error (HTTP {exc.response.status_code}): {exc.response.text[:200]}"
        except Exception as exc:
            return f"Cohere error: {exc}"

    async def close(self) -> None:
        await self._client.aclose()


# ---------------------------------------------------------------------------
# Model registry: manages multiple provider instances keyed by model slug
# ---------------------------------------------------------------------------


class ModelRegistry:
    """Holds multiple AI provider instances, keyed by model slug.

    Allows NOVA to be configured with several models at once (loaded from the
    .fcc catalogue) and select which one to use for AI explanations.
    """

    def __init__(self) -> None:
        self._providers: dict[str, AIProvider] = {}
        self._default_slug: str | None = None

    def register(self, slug: str, provider: AIProvider, default: bool = False) -> None:
        self._providers[slug] = provider
        if default or self._default_slug is None:
            self._default_slug = slug

    def get(self, slug: str | None = None) -> AIProvider | None:
        if slug is None:
            slug = self._default_slug
        return self._providers.get(slug)

    def default_slug(self) -> str | None:
        return self._default_slug

    def list_models(self) -> list[str]:
        return sorted(self._providers.keys())

    def enabled_models(self) -> list[str]:
        return sorted(s for s, p in self._providers.items() if p.enabled)

    async def close_all(self) -> None:
        for p in self._providers.values():
            await p.close()


def create_ai_provider(
    provider_type: str,
    api_key: str | None = None,
    base_url: str | None = None,
    model: str | None = None,
) -> AIProvider:
    """Factory function to create AI provider instances."""
    providers = {
        "nvidia": NVIDIAProvider,
        "openai": OpenAIProvider,
        "anthropic": AnthropicProvider,
        "groq": GroqProvider,
        "gemini": GeminiProvider,
        "cohere": CohereProvider,
        "openrouter": OpenRouterProvider,
        "sambanova": SambaNovaProvider,
        "siliconflow": SiliconFlowProvider,
        "zai": ZAIProvider,
        "local": LocalProvider,
    }
    provider_class = providers.get(provider_type.lower())
    if not provider_class:
        raise ValueError(
            f"Unknown AI provider: {provider_type}. "
            f"Available: {list(providers.keys())}"
        )
    if provider_class is LocalProvider:
        return LocalProvider()
    return provider_class(api_key=api_key, base_url=base_url, model=model)


def build_model_registry_from_config(config: Any) -> ModelRegistry:
    """Build a :class:`ModelRegistry` from a :class:`Config` instance.

    Registers the legacy single-model configuration (ai_provider / ai_model)
    plus any additional models listed in ``config.ai_models`` (a list of dicts
    with keys: slug, provider, model, api_key, base_url, default).
    """
    registry = ModelRegistry()

    # Legacy single model (backward compatible).
    if config.ai_enabled and config.ai_provider != "local":
        provider = create_ai_provider(
            provider_type=config.ai_provider,
            api_key=(
                config.nvidia_api_key if config.ai_provider == "nvidia" else config.ai_api_key
            ),
            base_url=config.nvidia_base_url if config.ai_provider == "nvidia" else None,
            model=config.nvidia_model if config.ai_provider == "nvidia" else config.ai_model,
        )
        registry.register(
            slug=f"{config.ai_provider}/{config.ai_model}",
            provider=provider,
            default=True,
        )

    # Additional models from config.ai_models.
    ai_models = getattr(config, "ai_models", None) or []
    for entry in ai_models:
        slug = entry.get("slug")
        provider_type = entry.get("provider", "openai")
        model = entry.get("model") or slug.split("/", 1)[-1] if slug else None
        if not slug or not model:
            continue
        provider = create_ai_provider(
            provider_type=provider_type,
            api_key=entry.get("api_key"),
            base_url=entry.get("base_url"),
            model=model,
        )
        registry.register(
            slug=slug,
            provider=provider,
            default=bool(entry.get("default")),
        )

    # Always keep local as a fallback.
    registry.register(slug="local/local", provider=LocalProvider(), default=registry._default_slug is None)
    return registry
