"""WebSocket endpoint for live metric streaming."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..collector import Collector

router = APIRouter()

collector: Collector | None = None


def _init_collector(coll: Collector) -> None:
    global collector
    collector = coll


@router.websocket("/ws/metrics")
async def metrics_ws(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        while True:
            if collector is None:
                await websocket.send_json({"error": "collector not initialised"})
                break
            sample = Collector.latest_sample
            if sample is not None:
                await websocket.send_json(collector.to_dict(sample))
            await asyncio.sleep(max(1, collector.sample_interval_seconds))
    except WebSocketDisconnect:
        pass
