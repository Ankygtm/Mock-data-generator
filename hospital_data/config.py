"""Hospital OPD domain configuration (database name + generator settings only).

General database server connection details (host, port, username, password, driver)
live in the project root `db_config.py` and root `.env`.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Optional

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from db_config import (  # noqa: E402
    _env_bool,
    _env_first,
    _env_int,
    build_database_url,
    get_connection_config,
    load_environment,
    mask_database_url,
    normalize_connection_name,
    reload_database_config,
)

# Also load optional hospital_data/.env without overriding root or shell env vars
load_environment([BASE_DIR / ".env"])
reload_database_config()

# Hospital domain database name (used across pgsql, mysql, sqlsrv) and SQLite path
DATABASE_NAME: str = _env_first(["HOSPITAL_DB_NAME"], "hospital_opd_demo") or "hospital_opd_demo"
SQLITE_DATABASE_PATH: str = (
    _env_first(["HOSPITAL_SQLITE_DB"], str(BASE_DIR / "hospital_opd_demo.db"))
    or str(BASE_DIR / "hospital_opd_demo.db")
)


def get_hospital_database_name(
    connection_name: Optional[str] = None,
    database: Optional[str] = None,
) -> str:
    """Resolve the database name (or SQLite file path) for the Hospital OPD domain."""
    conn = normalize_connection_name(connection_name)
    if database is not None and database.strip():
        clean_db = database.strip()
        if conn == "sqlite" and clean_db != ":memory:":
            has_sep = ("/" in clean_db) or ("\\" in clean_db)
            if not has_sep:
                filename = (
                    clean_db
                    if clean_db.endswith((".db", ".sqlite", ".sqlite3"))
                    else f"{clean_db}.db"
                )
                return str(BASE_DIR / filename)
        return clean_db
    if conn == "sqlite":
        return SQLITE_DATABASE_PATH
    return DATABASE_NAME


def get_hospital_connection_config(
    connection_name: Optional[str] = None,
    database: Optional[str] = None,
) -> dict[str, Any]:
    """Return shared connection details combined with the Hospital OPD database name."""
    target_db = get_hospital_database_name(connection_name=connection_name, database=database)
    return get_connection_config(connection_name=connection_name, database=target_db)


def build_hospital_database_url(
    connection_name: Optional[str] = None,
    database: Optional[str] = None,
) -> str:
    """Build SQLAlchemy URL using root connection details and Hospital OPD database name."""
    target_db = get_hospital_database_name(connection_name=connection_name, database=database)
    return build_database_url(connection_name=connection_name, database=target_db)


@dataclass
class GeneratorConfig:
    """Configuration for synthetic Hospital OPD data generation."""

    connection: Optional[str] = None
    database: Optional[str] = None
    random_seed: int = 42
    demo_source_marker: str = "DEMO_SYNTHETIC_HOSPITAL_OPD"
    synthetic_note_prefix: str = "[SYNTHETIC DEMO RECORD]"
    currency: str = "NPR"
    num_departments: int = 8
    num_doctors: int = 24
    num_patients: int = 180
    num_appointments: int = 800
    historical_days: int = 30
    future_days: int = 14
    slot_duration_minutes: int = 30
    reference_date: date = field(default_factory=date.today)
    scraped_data_path: Path = field(
        default_factory=lambda: BASE_DIR / "scraped_data" / "nepal_mediciti_data.json"
    )
    use_scraped_data: bool = True
    allow_production_db: bool = False

    def __post_init__(self) -> None:
        if isinstance(self.scraped_data_path, str):
            self.scraped_data_path = Path(self.scraped_data_path)
        if self.num_departments < 1:
            raise ValueError("num_departments must be at least 1.")
        if self.num_doctors < 1:
            raise ValueError("num_doctors must be at least 1.")
        if self.num_patients < 1:
            raise ValueError("num_patients must be positive.")
        if self.num_appointments < 1:
            raise ValueError("num_appointments must be positive.")
        if self.historical_days < 1 or self.future_days < 1:
            raise ValueError("historical_days and future_days must be positive.")
        if self.slot_duration_minutes not in (10, 15, 20, 30, 45, 60):
            raise ValueError("slot_duration_minutes must be one of 10, 15, 20, 30, 45, 60.")

    @property
    def resolved_database(self) -> str:
        """Return effective database name/path for this config's connection."""
        return get_hospital_database_name(
            connection_name=self.connection,
            database=self.database,
        )

    @classmethod
    def from_env(cls, **overrides: Any) -> GeneratorConfig:
        """Create GeneratorConfig from environment variables with optional keyword overrides."""
        ref_date_raw = _env_first(["DEMO_REFERENCE_DATE"])
        ref_date = date.fromisoformat(ref_date_raw) if ref_date_raw else date.today()

        params: dict[str, Any] = {
            "connection": _env_first(["DB_CONNECTION"]),
            "database": _env_first(["HOSPITAL_DB_NAME"]),
            "random_seed": _env_int(["DEMO_RANDOM_SEED"], 42),
            "demo_source_marker": _env_first(
                ["DEMO_SOURCE_MARKER"], "DEMO_SYNTHETIC_HOSPITAL_OPD"
            ),
            "synthetic_note_prefix": _env_first(
                ["DEMO_SYNTHETIC_PREFIX"], "[SYNTHETIC DEMO RECORD]"
            ),
            "currency": "NPR",
            "num_departments": _env_int(["DEMO_DEPARTMENTS"], 8),
            "num_doctors": _env_int(["DEMO_DOCTORS"], 24),
            "num_patients": _env_int(["DEMO_PATIENTS"], 180),
            "num_appointments": _env_int(["DEMO_APPOINTMENTS"], 800),
            "historical_days": _env_int(["DEMO_HISTORICAL_DAYS"], 30),
            "future_days": _env_int(["DEMO_FUTURE_DAYS"], 14),
            "slot_duration_minutes": _env_int(["DEMO_SLOT_DURATION"], 30),
            "reference_date": ref_date,
            "scraped_data_path": Path(
                _env_first(
                    ["DEMO_SCRAPED_DATA_PATH"],
                    str(BASE_DIR / "scraped_data" / "nepal_mediciti_data.json"),
                )
                or str(BASE_DIR / "scraped_data" / "nepal_mediciti_data.json")
            ),
            "use_scraped_data": _env_bool(["DEMO_USE_SCRAPED_DATA"], True),
            "allow_production_db": _env_bool(["DEMO_ALLOW_PRODUCTION_DB"], False),
        }
        for key, value in overrides.items():
            if value is not None:
                params[key] = value
        return cls(**params)


__all__ = [
    "BASE_DIR",
    "DATABASE_NAME",
    "GeneratorConfig",
    "PROJECT_ROOT",
    "SQLITE_DATABASE_PATH",
    "build_hospital_database_url",
    "get_hospital_connection_config",
    "get_hospital_database_name",
    "mask_database_url",
    "normalize_connection_name",
]
