"""SQLite database setup and session management for NOVA."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import Config


class Base(DeclarativeBase):
    pass


_engine = None
_SessionLocal = None


def init_db(config: Config) -> None:
    """Create the engine and session factory. Call once at startup."""
    global _engine, _SessionLocal
    db_path = Path(config.db_path)
    if not db_path.is_absolute():
        db_path = Path(__file__).resolve().parents[2] / db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    _engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    _SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=_engine)
    Base.metadata.create_all(bind=_engine)
    # Lightweight migrations for existing databases (SQLite does not support
    # REFERENCES in ALTER TABLE ADD COLUMN, so we add plain columns).
    with _engine.connect() as conn:
        # Add cpu_count to system_snapshots
        cols = [r[1] for r in conn.execute(
            text("PRAGMA table_info(system_snapshots)")
        ).fetchall()]
        if "cpu_count" not in cols:
            conn.execute(
                text("ALTER TABLE system_snapshots ADD COLUMN cpu_count INTEGER NOT NULL DEFAULT 1")
            )
        # Add host_id to system_snapshots
        if "host_id" not in cols:
            # Create default host first (hosts table created by create_all above)
            conn.execute(
                text("INSERT OR IGNORE INTO hosts (id, name, display_name, is_active, registered_at) "
                     "VALUES (1, 'localhost', 'Local Host', 1, datetime('now'))")
            )
            # SQLite doesn't support REFERENCES in ALTER TABLE ADD COLUMN
            conn.execute(
                text("ALTER TABLE system_snapshots ADD COLUMN host_id INTEGER NOT NULL DEFAULT 1")
            )
        # Add host_id to alerts
        alert_cols = [r[1] for r in conn.execute(
            text("PRAGMA table_info(alerts)")
        ).fetchall()]
        if "host_id" not in alert_cols:
            conn.execute(
                text("ALTER TABLE alerts ADD COLUMN host_id INTEGER NOT NULL DEFAULT 1")
            )
        # Add host_id to process_samples
        proc_cols = [r[1] for r in conn.execute(
            text("PRAGMA table_info(process_samples)")
        ).fetchall()]
        if "host_id" not in proc_cols:
            conn.execute(
                text("ALTER TABLE process_samples ADD COLUMN host_id INTEGER NOT NULL DEFAULT 1")
            )
        conn.commit()


def get_db() -> Iterator[Session]:
    """FastAPI dependency that yields a SQLAlchemy session."""
    if _SessionLocal is None:
        raise RuntimeError("Database not initialised. Call init_db() first.")
    db = _SessionLocal()
    try:
        yield db
    finally:
        db.close()


def engine():
    if _engine is None:
        raise RuntimeError("Database not initialised. Call init_db() first.")
    return _engine
