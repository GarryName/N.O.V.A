"""Pydantic schemas for NOVA API request/response bodies."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class AIModelConfig(BaseModel):
    """A single AI model configuration (one entry in the multi-model registry)."""

    slug: str  # e.g. "gemini/models/gemini-2.5-flash"
    provider: Literal[
        "local", "nvidia", "openai", "anthropic", "groq", "gemini",
        "cohere", "openrouter", "sambanova", "siliconflow", "zai",
    ]
    model: str  # model name passed to the provider (e.g. "gemini-2.5-flash")
    api_key: str | None = None  # kept in memory only, never persisted
    base_url: str | None = None
    default: bool = False  # whether this is the default model for explanations

    model_config = ConfigDict(extra="forbid")


class HostOut(BaseModel):
    id: int
    name: str
    display_name: str | None = None
    hostname: str | None = None
    ip_address: str | None = None
    os_type: str | None = None
    os_version: str | None = None
    cpu_count: int | None = None
    memory_total: int | None = None
    disk_total: int | None = None
    is_active: bool = True
    last_seen: datetime | None = None
    registered_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SystemSnapshotOut(BaseModel):
    id: int
    host_id: int
    timestamp: datetime
    cpu_percent: float
    cpu_count: int
    memory_total: int
    memory_available: int
    memory_percent: float
    disk_total: int
    disk_used: int
    disk_percent: float
    network_sent: int
    network_recv: int
    uptime_seconds: float
    process_count: int
    cpu_count: int
    platform: str

    model_config = ConfigDict(from_attributes=True)


class LatestMetricsOut(BaseModel):
    timestamp: datetime | None = None
    cpu_percent: float | None = None
    cpu_count: int | None = None
    memory_percent: float | None = None
    disk_percent: float | None = None
    process_count: int | None = None
    network_sent: int = 0
    network_recv: int = 0


class ProcessSampleOut(BaseModel):
    pid: int
    name: str
    cpu_percent: float
    memory_bytes: int
    memory_percent: float


class AlertOut(BaseModel):
    id: int
    host_id: int
    timestamp: datetime
    rule_name: str
    severity: str
    message: str
    metric_value: float | None
    threshold: float | None
    acknowledged: bool
    acknowledged_at: datetime | None
    acknowledged_by: str | None

    model_config = ConfigDict(from_attributes=True)


class AlertAck(BaseModel):
    acknowledged_by: str | None = None


class AlertRuleIn(BaseModel):
    name: str
    metric: Literal["cpu_percent", "memory_percent", "disk_percent"]
    operator: Literal["gt", "lt", "eq"]
    threshold: float = Field(ge=0, le=100)
    severity: Literal["info", "warning", "critical"] = "warning"
    sustained_seconds: int = Field(default=0, ge=0)
    enabled: bool = True
    webhook_url: str | None = None
    email_to: list[str] | None = None


class AlertRuleOut(AlertRuleIn):
    id: int | None = None

    model_config = ConfigDict(from_attributes=True)


class ConfigUpdate(BaseModel):
    """Validated settings accepted by the local settings API."""

    model_config = ConfigDict(extra="forbid")

    sample_interval_seconds: int | None = Field(default=None, ge=1, le=3600)
    retention_days: int | None = Field(default=None, ge=1, le=3650)
    redact_process_names: bool | None = None
    alert_dedup_window_seconds: int | None = Field(default=None, ge=0, le=86400)
    webhook_url: str | None = None
    smtp_host: str | None = None
    smtp_port: int | None = Field(default=None, ge=1, le=65535)
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from_addr: str | None = None
    smtp_use_tls: bool | None = None
    ai_enabled: bool | None = None
    ai_provider: Literal[
        "local", "nvidia", "openai", "anthropic", "groq", "gemini",
        "cohere", "openrouter", "sambanova", "siliconflow", "zai",
    ] | None = None
    ai_model: str | None = None
    ai_api_key: str | None = None
    ai_models: list[AIModelConfig] | None = None


class ConfigOut(BaseModel):
    sample_interval_seconds: int
    retention_days: int
    local_first: bool
    ai_enabled: bool
    ai_provider: str
    ai_model: str
    ai_models: list[AIModelConfig]
    alert_dedup_window_seconds: int
    host: str
    port: int


class AIExplainIn(BaseModel):
    metrics: dict[str, Any] = {}
    findings: list[dict[str, str]] = []


class AIExplainOut(BaseModel):
    explanation: str
