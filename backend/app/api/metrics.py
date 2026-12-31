"""REST endpoints for current and historical metrics."""

from __future__ import annotations

import csv
import io
import json
from typing import Any
from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from ..ai import AIProvider, ModelRegistry
from ..alerting import AlertingEngine, AlertRule
from ..collector import Collector
from ..config import Config
from ..database import engine, get_db
from ..diagnostics import diagnose
from ..model_catalog import default_catalog, list_available_models
from ..models import Alert, ProcessSample, SystemSnapshot
from ..schemas import (
    AIExplainIn,
    AIExplainOut,
    AIModelConfig,
    AlertRuleIn,
    AlertRuleOut,
    AlertOut,
    AlertAck,
    LatestMetricsOut,
    SystemSnapshotOut,
)

router = APIRouter()

# Module-level singletons wired up in main.py
collector: Collector | None = None
alerting_engine: AlertingEngine | None = None
config: Config | None = None
ai_registry: ModelRegistry | None = None


def _init_singletons(
    cfg: Config,
    coll: Collector,
    eng: AlertingEngine,
    ai: ModelRegistry | None = None,
) -> None:
    global collector, alerting_engine, config, ai_registry
    collector = coll
    alerting_engine = eng
    config = cfg
    ai_registry = ai


@router.get("/metrics/latest", response_model=LatestMetricsOut)
def latest_metrics(db: Session = Depends(get_db)) -> LatestMetricsOut:
    row = db.query(SystemSnapshot).order_by(desc(SystemSnapshot.timestamp)).first()
    if not row:
        # Fall back to the most recent WebSocket sample if the DB is empty
        sample = Collector.latest_sample
        if sample is None:
            return LatestMetricsOut(network_sent=0, network_recv=0)
        return LatestMetricsOut(
            cpu_percent=sample.cpu_percent,
            cpu_count=sample.cpu_count,
            memory_percent=sample.memory_percent,
            disk_percent=sample.disk_percent,
            process_count=sample.process_count,
            network_sent=sample.network_sent,
            network_recv=sample.network_recv,
        )
    return LatestMetricsOut(
        timestamp=row.timestamp,
        cpu_percent=row.cpu_percent,
        cpu_count=row.cpu_count,
        memory_percent=row.memory_percent,
        disk_percent=row.disk_percent,
        process_count=row.process_count,
        network_sent=row.network_sent,
        network_recv=row.network_recv,
    )


@router.get("/metrics/history", response_model=list[SystemSnapshotOut])
def metrics_history(
    limit: int = Query(120, ge=1, le=10000),
    db: Session = Depends(get_db),
) -> list[SystemSnapshotOut]:
    rows = (
        db.query(SystemSnapshot)
        .order_by(desc(SystemSnapshot.timestamp))
        .limit(limit)
        .all()
    )
    return rows


@router.get("/metrics/export")
def export_metrics(
    format: Literal["csv", "json"] = Query("csv"),
) -> StreamingResponse:
    fields = [
        "timestamp",
        "cpu_percent",
        "memory_percent",
        "disk_percent",
        "network_sent",
        "network_recv",
        "process_count",
        "cpu_count",
        "platform",
    ]

    def as_record(row: SystemSnapshot) -> dict[str, Any]:
        return {
            field: getattr(row, field).isoformat()
            if field == "timestamp"
            else getattr(row, field)
            for field in fields
        }

    def stream():
        with Session(engine()) as export_db:
            rows = export_db.query(SystemSnapshot).order_by(SystemSnapshot.timestamp).yield_per(1000)
            if format == "json":
                yield "["
                for index, row in enumerate(rows):
                    if index:
                        yield ","
                    yield json.dumps(as_record(row))
                yield "]"
                return

            output = io.StringIO(newline="")
            writer = csv.DictWriter(output, fieldnames=fields)
            writer.writeheader()
            yield output.getvalue()
            output.seek(0)
            output.truncate(0)
            for row in rows:
                writer.writerow(as_record(row))
                yield output.getvalue()
                output.seek(0)
                output.truncate(0)

    if format == "json":
        media_type = "application/json"
    else:
        media_type = "text/csv"
    return StreamingResponse(
        stream(),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="nova-metrics.{format}"'},
    )


@router.get("/diagnostics", response_model=list[dict[str, str]])
def get_diagnostics(db: Session = Depends(get_db)) -> list[dict[str, str]]:
    row = db.query(SystemSnapshot).order_by(desc(SystemSnapshot.timestamp)).first()
    history_rows = (
        db.query(SystemSnapshot)
        .order_by(desc(SystemSnapshot.timestamp))
        .limit(10)
        .all()
    )
    history = list(reversed(history_rows))
    if not row:
        # Fall back to the most recent WebSocket sample so diagnostics work
        # even when the REST collector has not yet written to the DB.
        sample = Collector.latest_sample
        if sample is None:
            return [
                {
                    "severity": "info",
                    "title": "No data",
                    "explanation": "Collector has not yet produced a sample.",
                    "evidence": "—",
                    "suggestion": "Start the collector.",
                }
            ]
        row_dict = {
            "cpu_percent": sample.cpu_percent,
            "memory_percent": sample.memory_percent,
            "disk_percent": sample.disk_percent,
            "process_count": sample.process_count,
            "top_processes": sample.top_processes,
        }
        hist = [
            {
                "cpu_percent": r.cpu_percent,
                "memory_percent": r.memory_percent,
                "disk_percent": r.disk_percent,
            }
            for r in history
        ] or [
            {
                "cpu_percent": sample.cpu_percent,
                "memory_percent": sample.memory_percent,
                "disk_percent": sample.disk_percent,
            }
        ]
        return diagnose(row_dict, hist)
    try:
        top_processes = json.loads(row.payload or "{}").get("top_processes", [])
    except (json.JSONDecodeError, AttributeError):
        top_processes = []
    sample = {
        "cpu_percent": row.cpu_percent,
        "memory_percent": row.memory_percent,
        "disk_percent": row.disk_percent,
        "process_count": row.process_count,
        "top_processes": top_processes,
    }
    hist = [
        {
            "cpu_percent": r.cpu_percent,
            "memory_percent": r.memory_percent,
            "disk_percent": r.disk_percent,
        }
        for r in history
    ]
    return diagnose(sample, hist)


@router.get("/processes", response_model=list[dict[str, Any]])
def processes(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    row = db.query(SystemSnapshot).order_by(desc(SystemSnapshot.timestamp)).first()
    if not row or not row.payload:
        # Fall back to the latest WebSocket sample
        sample = Collector.latest_sample
        if sample is None:
            return []
        process_list = sample.top_processes
        if config is not None and config.redact_process_names:
            return [{**process, "name": "Process"} for process in process_list]
        return process_list
    import json
    try:
        payload = json.loads(row.payload)
        process_list = payload.get("top_processes", [])
        if config is not None and config.redact_process_names:
            return [{**process, "name": "Process"} for process in process_list]
        return process_list
    except (json.JSONDecodeError, KeyError):
        return []


@router.post("/ai/explain", response_model=AIExplainOut)
async def ai_explain(body: AIExplainIn) -> AIExplainOut:
    """Ask the configured AI provider to explain current metrics + findings.

    Uses the default model unless ``body.metrics`` contains a ``"_model"`` key
    holding a specific model slug.
    """
    if ai_registry is None:
        return AIExplainOut(
            explanation="AI is not configured. Enable ai_enabled and configure at least one AI "
            "provider in nova.config.json, then restart."
        )
    slug = body.metrics.pop("_model", None) if isinstance(body.metrics, dict) else None
    provider = ai_registry.get(slug)
    if provider is None or not provider.enabled:
        available = ai_registry.enabled_models() if ai_registry else []
        return AIExplainOut(
            explanation=(
                f"AI model '{slug or ai_registry.default_slug()}' is not configured or not enabled. "
                f"Enabled models: {available}. Configure one in nova.config.json and restart."
            )
        )
    explanation = await provider.explain_metrics(body.metrics, body.findings)
    return AIExplainOut(explanation=explanation)


@router.get("/ai/models", response_model=list[dict[str, Any]])
def list_configured_models() -> list[dict[str, Any]]:
    """List the AI models currently configured in NOVA (with enablement status)."""
    if ai_registry is None:
        return []
    out: list[dict[str, Any]] = []
    for slug in ai_registry.list_models():
        provider = ai_registry.get(slug)
        out.append(
            {
                "slug": slug,
                "provider": slug.split("/", 1)[0] if "/" in slug else "unknown",
                "enabled": provider.enabled if provider else False,
                "default": slug == ai_registry.default_slug(),
            }
        )
    return out


@router.get("/ai/models/available", response_model=list[dict[str, Any]])
def list_available_catalog_models() -> list[dict[str, Any]]:
    """List all models available in the .fcc catalogue (candidates for configuration)."""
    return list_available_models()


@router.get("/alerts/rules", response_model=list[AlertRuleOut])
def list_rules(db: Session = Depends(get_db)) -> list[AlertRuleOut]:
    # Rules are stored in-memory on the engine; return current state
    if alerting_engine is None:
        return []
    return [
        AlertRuleOut(
            name=r.name,
            metric=r.metric,
            operator=r.operator,
            threshold=r.threshold,
            severity=r.severity,
            sustained_seconds=r.sustained_seconds,
            enabled=r.enabled,
            webhook_url=getattr(r, "webhook_url", None),
            email_to=getattr(r, "email_to", None),
        )
        for r in alerting_engine.rules
    ]


@router.post("/alerts/rules", response_model=AlertRuleOut)
def add_rule(rule_in: AlertRuleIn, db: Session = Depends(get_db)) -> AlertRuleOut:
    if alerting_engine is None:
        raise RuntimeError("Alerting engine not initialised")
    if config is None:
        raise RuntimeError("Configuration not initialised")
    if any(rule.name == rule_in.name for rule in alerting_engine.rules):
        from fastapi import HTTPException
        raise HTTPException(status_code=409, detail="A rule with this name already exists")
    rule = AlertRule(
        name=rule_in.name,
        metric=rule_in.metric,
        operator=rule_in.operator,
        threshold=rule_in.threshold,
        severity=rule_in.severity,
        sustained_seconds=rule_in.sustained_seconds,
        enabled=rule_in.enabled,
        webhook_url=rule_in.webhook_url,
        email_to=rule_in.email_to,
    )
    config.alert_rules.append(rule_in.model_dump())
    config.save()
    alerting_engine.add_rule(rule)
    return AlertRuleOut(
        name=rule.name,
        metric=rule.metric,
        operator=rule.operator,
        threshold=rule.threshold,
        severity=rule.severity,
        sustained_seconds=rule.sustained_seconds,
        enabled=rule.enabled,
        webhook_url=rule.webhook_url,
        email_to=rule.email_to,
    )


@router.get("/alerts", response_model=list[AlertOut])
def list_alerts(
    acknowledged: bool | None = None,
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[AlertOut]:
    q = db.query(Alert)
    if acknowledged is not None:
        q = q.filter(Alert.acknowledged == acknowledged)
    rows = q.order_by(desc(Alert.timestamp)).limit(limit).all()
    return rows


@router.post("/alerts/{alert_id}/acknowledge", response_model=AlertOut)
def acknowledge_alert(
    alert_id: int,
    ack: AlertAck,
    db: Session = Depends(get_db),
) -> AlertOut:
    row = db.query(Alert).filter(Alert.id == alert_id).first()
    if not row:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Alert not found")
    row.acknowledged = True
    from datetime import datetime

    row.acknowledged_at = datetime.utcnow()
    row.acknowledged_by = ack.acknowledged_by
    db.commit()
    db.refresh(row)
    return row
