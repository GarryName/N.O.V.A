"""NOVA FastAPI application. Entry point for the observability backend."""

from __future__ import annotations

import asyncio
import json
import logging
import time
import platform
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from sqlalchemy.orm import Session

from .ai import create_ai_provider, build_model_registry_from_config, ModelRegistry
from .alerting import AlertingEngine, AlertRule, WebhookHandler, EmailHandler
from .api import metrics as metrics_api
from .api.metrics import router as metrics_router, _init_singletons
from .api.ws import router as ws_router, _init_collector as _init_ws_collector, metrics_ws
from .collector import Collector
from .config import Config
from .database import Base, engine, init_db
from .models import Alert, Host, ProcessSample, SystemSnapshot
from .schemas import AIModelConfig, ConfigUpdate

logger = logging.getLogger(__name__)


async def collect_and_persist(coll: Collector, eng: AlertingEngine, cfg: Config) -> None:
    sample = coll.collect()
    values = coll.to_dict(sample)
    with Session(engine()) as db:
        host = db.query(Host).filter(Host.name == "localhost").first()
        if host is None:
            host = Host(
                name="localhost",
                display_name="This device",
                hostname=platform.node(),
                os_type=platform.system(),
                os_version=platform.version(),
                cpu_count=sample.cpu_count,
                memory_total=sample.memory_total,
                disk_total=sample.disk_total,
            )
            db.add(host)
            db.flush()
        db.add(
            SystemSnapshot(
                host_id=host.id,
                cpu_percent=sample.cpu_percent,
                memory_total=sample.memory_total,
                memory_available=sample.memory_available,
                memory_percent=sample.memory_percent,
                disk_total=sample.disk_total,
                disk_used=sample.disk_used,
                disk_percent=sample.disk_percent,
                network_sent=sample.network_sent,
                network_recv=sample.network_recv,
                uptime_seconds=sample.uptime_seconds,
                process_count=sample.process_count,
                cpu_count=sample.cpu_count,
                platform=sample.platform_name,
                payload=json.dumps({"top_processes": sample.top_processes}),
            )
        )
        events = await eng.evaluate(values)
        for event in events:
            db.add(
                Alert(
                    host_id=host.id,
                    rule_name=event.rule_name,
                    severity=event.severity,
                    message=event.message,
                    metric_value=event.metric_value,
                    threshold=event.threshold,
                    dedup_key=event.dedup_key,
                )
            )
        db.commit()


async def collection_loop(coll: Collector, eng: AlertingEngine, cfg: Config) -> None:
    next_retention_cleanup = 0.0
    await asyncio.sleep(max(1, cfg.sample_interval_seconds))
    while True:
        try:
            coll.sample_interval_seconds = cfg.sample_interval_seconds
            coll.redact_process_names = cfg.redact_process_names
            eng.dedup_window_seconds = cfg.alert_dedup_window_seconds
            await collect_and_persist(coll, eng, cfg)
            now = time.monotonic()
            if now >= next_retention_cleanup:
                cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=cfg.retention_days)
                with Session(engine()) as db:
                    db.query(SystemSnapshot).filter(SystemSnapshot.timestamp < cutoff).delete()
                    db.commit()
                next_retention_cleanup = now + 3600
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("NOVA collection cycle failed")
        await asyncio.sleep(max(1, cfg.sample_interval_seconds))


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialise DB
    init_db(config)
    Base.metadata.create_all(bind=engine())
    # Wire singletons
    coll = Collector(
        sample_interval_seconds=config.sample_interval_seconds,
        redact_process_names=config.redact_process_names,
    )
    eng = AlertingEngine(dedup_window_seconds=config.alert_dedup_window_seconds)
    for rule_config in config.alert_rules:
        eng.add_rule(AlertRule(**rule_config))

    # Add notification handlers from config
    if config.webhook_url:
        eng.add_notification_handler(WebhookHandler())
    if config.smtp_host and config.smtp_port:
        eng.add_notification_handler(EmailHandler(
            smtp_host=config.smtp_host,
            smtp_port=config.smtp_port,
            username=config.smtp_username,
            password=config.smtp_password,
            from_addr=config.smtp_from_addr,
            use_tls=config.smtp_use_tls,
        ))

    ai_registry = build_model_registry_from_config(config) if config.ai_enabled else None
    _init_singletons(config, coll, eng, ai_registry)
    _init_ws_collector(coll)
    await collect_and_persist(coll, eng, config)
    collection_task = asyncio.create_task(collection_loop(coll, eng, config))
    try:
        yield
    finally:
        collection_task.cancel()
        try:
            await collection_task
        except asyncio.CancelledError:
            pass
        if ai_registry is not None:
            await ai_registry.close_all()
        coll.close()


app = FastAPI(title="NOVA Intelligent System Observatory", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Load config early for lifespan
config = Config.load()

app.include_router(metrics_router, prefix="/api")
app.include_router(ws_router, prefix="/api")

# Register WebSocket route directly on the app (router prefix doesn't always
# register WebSocket routes in newer FastAPI/Starlette versions)
app.websocket("/api/ws/metrics")(metrics_ws)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/config")
def get_config():
    ai_runtime_active = metrics_api.ai_registry is not None
    provider_keys = {
        "local": True,
        "nvidia": bool(config.nvidia_api_key or config.ai_api_key or os.getenv("NVIDIA_API_KEY")),
        "openai": bool(config.ai_api_key or os.getenv("OPENAI_API_KEY")),
        "anthropic": bool(config.ai_api_key or os.getenv("ANTHROPIC_API_KEY")),
        "groq": bool(config.groq_api_key or config.ai_api_key or os.getenv("GROQ_API_KEY")),
        "gemini": bool(config.gemini_api_key or config.ai_api_key or os.getenv("GEMINI_API_KEY")),
        "cohere": bool(config.cohere_api_key or config.ai_api_key or os.getenv("COHERE_API_KEY")),
        "openrouter": bool(config.openrouter_api_key or config.ai_api_key or os.getenv("OPENROUTER_API_KEY")),
        "sambanova": bool(config.sambanova_api_key or config.ai_api_key or os.getenv("SAMBANOVA_API_KEY")),
        "siliconflow": bool(config.siliconflow_api_key or config.ai_api_key or os.getenv("SILICONFLOW_API_KEY")),
        "zai": bool(config.zai_api_key or config.ai_api_key or os.getenv("ZAI_API_KEY")),
    }
    ai_models_out = [
        AIModelConfig(
            slug=m.get("slug", ""),
            provider=m.get("provider", "openai"),
            model=m.get("model", ""),
            api_key=None,
            base_url=m.get("base_url"),
            default=bool(m.get("default", False)),
        )
        for m in (config.ai_models or [])
    ]
    return {
        "sample_interval_seconds": config.sample_interval_seconds,
        "retention_days": config.retention_days,
        "local_first": config.local_first,
        "redact_process_names": config.redact_process_names,
        "ai_enabled": config.ai_enabled,
        "ai_runtime_active": ai_runtime_active,
        "ai_provider": config.ai_provider,
        "ai_model": config.ai_model,
        "nvidia_model": config.nvidia_model,
        "ai_models": ai_models_out,
        "ai_configured": provider_keys.get(config.ai_provider, False),
        "nvidia_configured": bool(config.nvidia_api_key or os.getenv("NVIDIA_API_KEY")),
        "provider_configured": provider_keys,
        "alert_dedup_window_seconds": config.alert_dedup_window_seconds,
        "host": config.host,
        "port": config.port,
        "webhook_url": config.webhook_url,
        "smtp_host": config.smtp_host,
        "smtp_port": config.smtp_port,
        "smtp_username": config.smtp_username,
        "smtp_from_addr": config.smtp_from_addr,
        "smtp_use_tls": config.smtp_use_tls,
    }


@app.post("/api/config")
def update_config(payload: ConfigUpdate):
    """Validate and save settings; secret values remain memory-only until restart."""
    previous_ai_config = (
        config.ai_enabled,
        config.ai_provider,
        config.ai_model,
        config.ai_api_key,
        config.nvidia_api_key,
        json.dumps(config.ai_models, sort_keys=True),
    )
    fields = payload.model_dump(exclude_unset=True)
    for key, value in fields.items():
        if key == "ai_api_key":
            # Keep provider credentials in memory only; Config.save intentionally omits them.
            if config.ai_provider == "nvidia":
                config.nvidia_api_key = value or ""
            else:
                config.ai_api_key = value or ""
        elif key == "ai_models":
            # Store model configs as plain dicts (api_key kept in memory only).
            config.ai_models = [
                m if isinstance(m, dict) else m.model_dump()
                for m in (value or [])
            ]
        elif hasattr(config, key):
            setattr(config, key, value)

    config.save()
    if metrics_api.collector is not None:
        metrics_api.collector.sample_interval_seconds = config.sample_interval_seconds
        metrics_api.collector.redact_process_names = config.redact_process_names
        sample = Collector.latest_sample
        if config.redact_process_names and sample is not None:
            for process in sample.top_processes:
                process["name"] = "Process"
    if metrics_api.alerting_engine is not None:
        metrics_api.alerting_engine.dedup_window_seconds = config.alert_dedup_window_seconds
    if "retention_days" in fields:
        cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=config.retention_days)
        with Session(engine()) as db:
            db.query(SystemSnapshot).filter(SystemSnapshot.timestamp < cutoff).delete()
            db.commit()
    restart_required = previous_ai_config != (
        config.ai_enabled,
        config.ai_provider,
        config.ai_model,
        config.ai_api_key,
        config.nvidia_api_key,
        json.dumps(config.ai_models, sort_keys=True),
    )
    if restart_required:
        metrics_api.ai_registry = None
    return {
        "message": (
            "Monitoring preferences apply immediately."
            + (" Restart NOVA to activate AI provider changes." if restart_required else "")
        ),
        "restart_required": restart_required,
        "secrets_persisted": False,
    }


# Serve frontend (mounted LAST so API routes take precedence)
FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
