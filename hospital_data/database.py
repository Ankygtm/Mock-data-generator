"""Hospital OPD domain database adapter wrapping shared root db_connection."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Optional

from sqlalchemy import inspect as sa_inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.schema import SetColumnComment, SetTableComment

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from db_connection import (  # noqa: E402
    assert_safe_database,
    get_engine,
    get_session_factory,
    session_scope,
    test_connection,
)
from hospital_data.config import get_hospital_database_name  # noqa: E402
from hospital_data.models import Base  # noqa: E402

logger = logging.getLogger(__name__)


def get_hospital_engine(
    connection_name: Optional[str] = None,
    database: Optional[str] = None,
    echo: bool = False,
    allow_production_db: bool = False,
) -> Engine:
    """Create a SQLAlchemy Engine bound to the Hospital OPD domain database."""
    target_db = get_hospital_database_name(
        connection_name=connection_name,
        database=database,
    )
    return get_engine(
        connection_name=connection_name,
        database=target_db,
        echo=echo,
        allow_production_db=allow_production_db,
    )


def init_schema(engine: Engine) -> None:
    """Create all normalized Hospital OPD tables and apply lightweight additive migrations."""
    logger.info("Ensuring Hospital OPD database tables exist (CREATE TABLE IF NOT EXISTS)...")
    Base.metadata.create_all(bind=engine, checkfirst=True)

    inspector = sa_inspect(engine)
    table_names = set(inspector.get_table_names())
    if "doctors" in table_names:
        existing_cols = {col["name"] for col in inspector.get_columns("doctors")}
        with engine.begin() as conn:
            if "designation" not in existing_cols:
                conn.execute(text("ALTER TABLE doctors ADD COLUMN designation VARCHAR(120)"))
            if "profile_url" not in existing_cols:
                conn.execute(text("ALTER TABLE doctors ADD COLUMN profile_url VARCHAR(255)"))
            if "biography" not in existing_cols:
                conn.execute(text("ALTER TABLE doctors ADD COLUMN biography TEXT"))
            if "clinical_interests" not in existing_cols:
                conn.execute(text("ALTER TABLE doctors ADD COLUMN clinical_interests TEXT"))
            if "languages_spoken" not in existing_cols:
                conn.execute(text("ALTER TABLE doctors ADD COLUMN languages_spoken VARCHAR(255)"))
            if engine.dialect.name == "postgresql":
                conn.execute(
                    text(
                        "ALTER TABLE doctors "
                        "ALTER COLUMN specialization TYPE VARCHAR(255), "
                        "ALTER COLUMN qualification TYPE VARCHAR(255)"
                    )
                )
    if "lab_orders" in table_names:
        lab_cols = {col["name"] for col in inspector.get_columns("lab_orders")}
        with engine.begin() as conn:
            if "sample_id" not in lab_cols:
                conn.execute(text("ALTER TABLE lab_orders ADD COLUMN sample_id VARCHAR(32)"))
            if "report_access_password" not in lab_cols:
                conn.execute(
                    text("ALTER TABLE lab_orders ADD COLUMN report_access_password VARCHAR(32)")
                )
            if "bill_receipt_number" not in lab_cols:
                conn.execute(
                    text("ALTER TABLE lab_orders ADD COLUMN bill_receipt_number VARCHAR(32)")
                )
            if engine.dialect.name == "postgresql":
                conn.execute(
                    text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS ix_lab_orders_sample_id "
                        "ON lab_orders (sample_id)"
                    )
                )
    if "health_packages" in table_names:
        pkg_cols = {col["name"] for col in inspector.get_columns("health_packages")}
        if "included_tests" not in pkg_cols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE health_packages ADD COLUMN included_tests TEXT"))
    if "patients" in table_names:
        pat_cols = {col["name"]: col for col in inspector.get_columns("patients")}
        with engine.begin() as conn:
            if "municipality" not in pat_cols:
                conn.execute(text("ALTER TABLE patients ADD COLUMN municipality VARCHAR(100)"))
            if "location_area" not in pat_cols:
                conn.execute(text("ALTER TABLE patients ADD COLUMN location_area VARCHAR(100)"))
            if engine.dialect.name == "postgresql":
                email_col = pat_cols.get("email")
                if email_col and not email_col.get("nullable", True):
                    conn.execute(text("ALTER TABLE patients ALTER COLUMN email DROP NOT NULL"))
    if "opd_visits" in table_names:
        visit_cols = {col["name"]: col for col in inspector.get_columns("opd_visits")}
        with engine.begin() as conn:
            for col_name, col_ddl in (
                ("chief_complaint", "TEXT"),
                ("clinical_notes", "TEXT"),
                ("examination_findings", "TEXT"),
                ("vitals_summary", "TEXT"),
                ("advice_and_precautions", "TEXT"),
                ("follow_up_date", "DATE"),
                ("recommended_tests_fee_npr", "NUMERIC(10, 2) NOT NULL DEFAULT 0.00"),
                ("total_visit_revenue_npr", "NUMERIC(10, 2)"),
            ):
                if col_name not in visit_cols:
                    conn.execute(text(f"ALTER TABLE opd_visits ADD COLUMN {col_name} {col_ddl}"))
            if engine.dialect.name == "postgresql":
                for nullable_col in (
                    "check_in_time",
                    "consultation_start_time",
                    "consultation_end_time",
                    "waiting_time_minutes",
                    "appointment_delay_minutes",
                    "consultation_duration_minutes",
                ):
                    col_meta = visit_cols.get(nullable_col)
                    if col_meta and not col_meta.get("nullable", True):
                        conn.execute(
                            text(f"ALTER TABLE opd_visits ALTER COLUMN {nullable_col} DROP NOT NULL")
                        )
    if "prescriptions" in table_names:
        rx_cols = {col["name"] for col in inspector.get_columns("prescriptions")}
        with engine.begin() as conn:
            if "route" not in rx_cols:
                conn.execute(
                    text("ALTER TABLE prescriptions ADD COLUMN route VARCHAR(40) NOT NULL DEFAULT 'Oral'")
                )
            if "timing" not in rx_cols:
                conn.execute(text("ALTER TABLE prescriptions ADD COLUMN timing VARCHAR(80)"))

    sync_schema_comments(engine)


def sync_schema_comments(engine: Engine) -> None:
    """Apply SQLAlchemy table and column comments to existing databases where supported."""
    dialect = engine.dialect.name
    if dialect not in ("postgresql", "mysql"):
        return

    logger.info("Synchronizing table and column comments on '%s'...", dialect)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.comment:
                conn.execute(SetTableComment(table))
            if dialect == "postgresql":
                for column in table.columns:
                    if column.comment:
                        conn.execute(SetColumnComment(column))


__all__ = [
    "assert_safe_database",
    "get_engine",
    "get_hospital_engine",
    "get_session_factory",
    "init_schema",
    "session_scope",
    "sync_schema_comments",
    "test_connection",
]
