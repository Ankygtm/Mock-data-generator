"""Shared database engine and session helpers across all mock data domains."""

from __future__ import annotations

import logging
import re
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional
from urllib.parse import urlsplit

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from db_config import (
    build_database_url,
    get_connection_config,
    mask_database_url,
)

logger = logging.getLogger(__name__)

_DRIVER_INSTALL_HINTS: dict[str, str] = {
    "pgsql": "psycopg2-binary (uv sync or: uv add psycopg2-binary)",
    "mysql": "PyMySQL and cryptography (uv sync or: uv add PyMySQL cryptography)",
    "sqlsrv": "pyodbc and Microsoft ODBC Driver for SQL Server (uv sync --extra sqlsrv)",
}


def _looks_like_production_db(name_or_url: str) -> bool:
    """Return True if a database name or URL path looks like a production database."""
    target = name_or_url.strip().lower()
    if not target:
        return False
    if "production" in target:
        return True
    tokens = [tok for tok in re.split(r"[^a-z0-9]+", target) if tok]
    return "prod" in tokens


def assert_safe_database(
    connection_name: Optional[str] = None,
    database: Optional[str] = None,
    allow_production_db: bool = False,
) -> None:
    """Prevent accidental execution against a database named like production."""
    if allow_production_db:
        return

    cfg = get_connection_config(connection_name, database=database)
    db_name = str(cfg.get("database") or "")
    explicit_url = str(cfg.get("url") or "")
    url_path = urlsplit(explicit_url).path if explicit_url else ""

    if _looks_like_production_db(db_name) or (
        not database and _looks_like_production_db(url_path)
    ):
        raise RuntimeError(
            f"Refusing to run against database {db_name or explicit_url!r} because its name "
            "appears to target a production environment. Use a dedicated dev/demo database "
            "or pass allow_production_db=True / --allow-prod-name if explicitly intended."
        )


def get_engine(
    connection_name: Optional[str] = None,
    database: Optional[str] = None,
    echo: bool = False,
    allow_production_db: bool = False,
) -> Engine:
    """Create a configured SQLAlchemy Engine using shared connection config and domain DB name."""
    cfg = get_connection_config(connection_name, database=database)
    conn_type = cfg["name"]
    assert_safe_database(
        conn_type,
        database=database,
        allow_production_db=allow_production_db,
    )

    url = build_database_url(conn_type, database=database)
    logger.info(
        "Connecting using '%s' (database=%s, url=%s)",
        conn_type,
        cfg.get("database"),
        mask_database_url(url),
    )

    engine_kwargs: dict[str, object] = {"echo": echo, "future": True}

    if conn_type == "sqlite":
        db_path = str(cfg.get("database") or "")
        if db_path and db_path != ":memory:":
            Path(db_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        engine_kwargs["connect_args"] = {"check_same_thread": False}
    elif conn_type == "pgsql":
        engine_kwargs["pool_pre_ping"] = True
        schema = str(cfg.get("schema") or "").strip()
        if schema and not cfg.get("url"):
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", schema):
                raise ValueError(f"Invalid PostgreSQL schema name: {schema!r}")
            engine_kwargs["connect_args"] = {"options": f"-csearch_path={schema}"}
    elif conn_type == "mysql":
        engine_kwargs["pool_pre_ping"] = True
        engine_kwargs["pool_recycle"] = 3600
    elif conn_type == "sqlsrv":
        engine_kwargs["pool_pre_ping"] = True

    try:
        engine = create_engine(url, **engine_kwargs)
    except ModuleNotFoundError as exc:
        hint = _DRIVER_INSTALL_HINTS.get(conn_type, str(exc))
        raise RuntimeError(
            f"Missing database driver for connection '{conn_type}'. Install: {hint}"
        ) from exc

    if conn_type == "sqlite":

        @event.listens_for(engine, "connect")
        def _enable_sqlite_foreign_keys(dbapi_connection: object, _connection_record: object) -> None:
            cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def get_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Return a SQLAlchemy sessionmaker bound to the provided engine."""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


@contextmanager
def session_scope(engine: Engine) -> Iterator[Session]:
    """Provide a transactional scope around a series of database operations."""
    factory = get_session_factory(engine)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def test_connection(engine: Engine) -> None:
    """Verify database connectivity using a lightweight SELECT 1 query."""
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    logger.info("Database connection check succeeded.")
