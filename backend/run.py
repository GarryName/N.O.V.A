"""Run the NOVA backend server."""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure package imports work when run as a script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import uvicorn  # noqa: E402

from app.config import Config  # noqa: E402

if __name__ == "__main__":
    cfg = Config.load()
    uvicorn.run(
        "app.main:app",
        host=cfg.host,
        port=cfg.port,
        reload=False,
    )
