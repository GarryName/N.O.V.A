"""NOVA configuration. Loads from nova.config.json and .env with sensible defaults."""

from __future__ import annotations

import copy
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

try:
    from dotenv import load_dotenv  # type: ignore
except Exception:  # pragma: no cover - dotenv is optional but recommended
    load_dotenv = None  # type: ignore


CONFIG_FILE = Path(__file__).resolve().parents[2] / "nova.config.json"
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


_DEFAULTS = {
    "sample_interval_seconds": 5,
    "retention_days": 30,
    "db_path": "nova.db",
    "local_first": True,
    "redact_process_names": False,
    "ai_enabled": False,
    "ai_api_key": "",
    "ai_model": "gpt-4o-mini",
    "ai_provider": "local",  # local | nvidia | openai | anthropic | groq | gemini | cohere | openrouter | sambanova | siliconflow | zai
    "nvidia_api_key": "",
    "nvidia_base_url": "https://integrate.api.nvidia.com/v1",
    "nvidia_model": "meta/llama-3.1-8b-instruct",
    # Additional provider API keys (loaded from .env / env vars)
    "groq_api_key": "",
    "gemini_api_key": "",
    "cohere_api_key": "",
    "openrouter_api_key": "",
    "sambanova_api_key": "",
    "siliconflow_api_key": "",
    "zai_api_key": "",
    # Multiple model configurations (list of {slug, provider, model, api_key, base_url, default})
    "ai_models": [
        # NVIDIA NIM
        {"slug": "nvidia/nemotron-3.5-super-vl-120b-a12b", "provider": "nvidia", "model": "nvidia/nemotron-3.5-super-vl-120b-a12b", "base_url": "https://integrate.api.nvidia.com/v1", "default": True},
        {"slug": "nvidia/llama-3.1-8b-instruct", "provider": "nvidia", "model": "meta/llama-3.1-8b-instruct", "base_url": "https://integrate.api.nvidia.com/v1"},
        # OpenAI
        {"slug": "openai/gpt-4o-mini", "provider": "openai", "model": "gpt-4o-mini"},
        {"slug": "openai/gpt-4o", "provider": "openai", "model": "gpt-4o"},
        {"slug": "openai/gpt-3.5-turbo", "provider": "openai", "model": "gpt-3.5-turbo"},
        # Anthropic
        {"slug": "anthropic/claude-3-5-sonnet-20241022", "provider": "anthropic", "model": "claude-3-5-sonnet-20241022"},
        {"slug": "anthropic/claude-3-haiku-20240307", "provider": "anthropic", "model": "claude-3-haiku-20240307"},
        {"slug": "anthropic/claude-3-opus-20240229", "provider": "anthropic", "model": "claude-3-opus-20240229"},
        # Groq
        {"slug": "groq/llama-3.3-70b-versatile", "provider": "groq", "model": "llama-3.3-70b-versatile"},
        {"slug": "groq/mixtral-8x7b-32768", "provider": "groq", "model": "mixtral-8x7b-32768"},
        {"slug": "groq/gemma-7b-it", "provider": "groq", "model": "gemma-7b-it"},
        # Gemini
        {"slug": "gemini/gemini-2.5-flash", "provider": "gemini", "model": "gemini-2.5-flash"},
        {"slug": "gemini/gemini-1.5-pro", "provider": "gemini", "model": "gemini-1.5-pro"},
        {"slug": "gemini/gemini-1.5-flash", "provider": "gemini", "model": "gemini-1.5-flash"},
        # Cohere
        {"slug": "cohere/command-a-03-2025", "provider": "cohere", "model": "command-a-03-2025"},
        {"slug": "cohere/command-r-plus", "provider": "cohere", "model": "command-r-plus"},
        {"slug": "cohere/command-r", "provider": "cohere", "model": "command-r"},
        {"slug": "cohere/command-r7b-12-2024", "provider": "cohere", "model": "command-r7b-12-2024"},
        # OpenRouter
        {"slug": "openrouter/anthropic/claude-3.5-sonnet", "provider": "openrouter", "model": "anthropic/claude-3.5-sonnet"},
        {"slug": "openrouter/meta-llama/llama-3.1-405b-instruct", "provider": "openrouter", "model": "meta-llama/llama-3.1-405b-instruct"},
        {"slug": "openrouter/google/gemini-2.0-flash-exp", "provider": "openrouter", "model": "google/gemini-2.0-flash-exp"},
        # SambaNova
        {"slug": "sambanova/Meta-Llama-3.1-8B-Instruct", "provider": "sambanova", "model": "Meta-Llama-3.1-8B-Instruct"},
        {"slug": "sambanova/Meta-Llama-3.1-70B-Instruct", "provider": "sambanova", "model": "Meta-Llama-3.1-70B-Instruct"},
        # SiliconFlow
        {"slug": "siliconflow/Qwen/Qwen2.5-7B-Instruct", "provider": "siliconflow", "model": "Qwen/Qwen2.5-7B-Instruct"},
        {"slug": "siliconflow/Qwen/Qwen2.5-14B-Instruct", "provider": "siliconflow", "model": "Qwen/Qwen2.5-14B-Instruct"},
        {"slug": "siliconflow/Qwen/Qwen2.5-32B-Instruct", "provider": "siliconflow", "model": "Qwen/Qwen2.5-32B-Instruct"},
        # ZAI
        {"slug": "zai/glm-4.5", "provider": "zai", "model": "glm-4.5"},
        {"slug": "zai/glm-4-v-9b", "provider": "zai", "model": "glm-4-v-9b"},
        # DeepSeek
        {"slug": "deepseek/deepseek-chat", "provider": "deepseek", "model": "deepseek-chat"},
        {"slug": "deepseek/deepseek-coder", "provider": "deepseek", "model": "deepseek-coder"},
        # Mistral AI
        {"slug": "mistral/mistral-large-latest", "provider": "mistral", "model": "mistral-large-latest"},
        {"slug": "mistral/mistral-nemo", "provider": "mistral", "model": "mistral-nemo"},
        {"slug": "mistral/codestral-latest", "provider": "mistral", "model": "codestral-latest"},
        # Together AI
        {"slug": "together/meta-llama/Meta-Llama-3.1-70B-Instruct-Turbo", "provider": "together", "model": "meta-llama/Meta-Llama-3.1-70B-Instruct-Turbo"},
        {"slug": "together/mistralai/Mixtral-8x22B-Instruct-v0.1", "provider": "together", "model": "mistralai/Mixtral-8x22B-Instruct-v0.1"},
    ],
    "alert_dedup_window_seconds": 300,
    "alert_rules": [
        {
            "name": "High CPU",
            "metric": "cpu_percent",
            "operator": "gt",
            "threshold": 85.0,
            "severity": "warning",
            "sustained_seconds": 30,
            "enabled": True,
        },
        {
            "name": "High Memory",
            "metric": "memory_percent",
            "operator": "gt",
            "threshold": 90.0,
            "severity": "critical",
            "sustained_seconds": 30,
            "enabled": True,
        },
        {
            "name": "High Disk",
            "metric": "disk_percent",
            "operator": "gt",
            "threshold": 90.0,
            "severity": "warning",
            "sustained_seconds": 60,
            "enabled": True,
        },
    ],
    "host": "127.0.0.1",
    "port": 8765,
    # Notification settings
    "webhook_url": "",
    "smtp_host": "",
    "smtp_port": 587,
    "smtp_username": "",
    "smtp_password": "",
    "smtp_from_addr": "",
    "smtp_use_tls": True,
}


@dataclass
class Config:
    sample_interval_seconds: int = 5
    retention_days: int = 30
    db_path: str = "nova.db"
    local_first: bool = True
    redact_process_names: bool = False
    ai_enabled: bool = False
    ai_api_key: str = ""
    ai_model: str = "gpt-4o-mini"
    ai_provider: str = "local"
    nvidia_api_key: str = ""
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    nvidia_model: str = "meta/llama-3.1-8b-instruct"
    # Additional provider API keys
    groq_api_key: str = ""
    gemini_api_key: str = ""
    cohere_api_key: str = ""
    openrouter_api_key: str = ""
    sambanova_api_key: str = ""
    siliconflow_api_key: str = ""
    zai_api_key: str = ""
    # Multiple model configurations
    ai_models: list = field(default_factory=list)
    alert_dedup_window_seconds: int = 300
    alert_rules: list[dict] = field(default_factory=lambda: [dict(rule) for rule in _DEFAULTS["alert_rules"]])
    host: str = "127.0.0.1"
    port: int = 8765
    # Notification settings
    webhook_url: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_addr: str = ""
    smtp_use_tls: bool = True
    extra: dict = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path | str | None = None) -> "Config":
        path = Path(path) if path else CONFIG_FILE
        data = copy.deepcopy(_DEFAULTS)
        # Load .env into environment (does not overwrite existing env vars)
        if load_dotenv is not None and ENV_FILE.exists():
            load_dotenv(dotenv_path=ENV_FILE, override=False)
        if path.exists():
            try:
                with open(path, "r", encoding="utf-8") as f:
                    user_cfg = json.load(f)
                if isinstance(user_cfg, dict):
                    data.update(user_cfg)
            except (OSError, json.JSONDecodeError):
                pass
        # Allow env overrides (NOVA_* prefix). Skip list/dict fields (ai_models).
        for key in list(data.keys()):
            if isinstance(data[key], (list, dict)):
                continue
            env_val = os.environ.get(f"NOVA_{key.upper()}")
            if env_val is not None:
                if isinstance(data[key], bool):
                    data[key] = env_val.lower() in ("1", "true", "yes", "on")
                elif isinstance(data[key], int):
                    try:
                        data[key] = int(env_val)
                    except ValueError:
                        pass
                else:
                    data[key] = env_val
        # Provider API keys from their dedicated env vars (as found in ~/.fcc/.env)
        _provider_env_keys = {
            "nvidia_api_key": "NVIDIA_API_KEY",
            "groq_api_key": "GROQ_API_KEY",
            "gemini_api_key": "GEMINI_API_KEY",
            "cohere_api_key": "COHERE_API_KEY",
            "openrouter_api_key": "OPENROUTER_API_KEY",
            "sambanova_api_key": "SAMBANOVA_API_KEY",
            "siliconflow_api_key": "SILICONFLOW_API_KEY",
            "zai_api_key": "ZAI_API_KEY",
        }
        for cfg_key, env_key in _provider_env_keys.items():
            if not data.get(cfg_key):
                data[cfg_key] = os.environ.get(env_key, "")
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})

    def save(self, path: Path | str | None = None) -> None:
        path = Path(path) if path else CONFIG_FILE
        safe_ai_models = []
        for model in self.ai_models:
            values = model.model_dump() if hasattr(model, "model_dump") else model
            safe_ai_models.append({key: value for key, value in values.items() if key != "api_key"})
        data = {
            "sample_interval_seconds": self.sample_interval_seconds,
            "retention_days": self.retention_days,
            "db_path": self.db_path,
            "local_first": self.local_first,
            "redact_process_names": self.redact_process_names,
            "ai_enabled": self.ai_enabled,
            "ai_model": self.ai_model,
            "ai_provider": self.ai_provider,
            "nvidia_base_url": self.nvidia_base_url,
            "nvidia_model": self.nvidia_model,
            "ai_models": safe_ai_models,
            "alert_dedup_window_seconds": self.alert_dedup_window_seconds,
            "alert_rules": self.alert_rules,
            "host": self.host,
            "port": self.port,
            "webhook_url": self.webhook_url,
            "smtp_host": self.smtp_host,
            "smtp_port": self.smtp_port,
            "smtp_username": self.smtp_username,
            "smtp_from_addr": self.smtp_from_addr,
            "smtp_use_tls": self.smtp_use_tls,
        }
        data.update(self.extra)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

