"""Safe demo-only cleanup utilities (never touches non-demo records)."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from hospital_data.config import GeneratorConfig
from hospital_data.database import get_hospital_engine, init_schema, session_scope, test_connection
from hospital_data.models import DELETE_ORDER

logger = logging.getLogger(__name__)


def count_demo_records(session: Session, demo_source_marker: str) -> dict[str, int]:
    """Count records tagged with the given demo_source_marker across all tables."""
    counts: dict[str, int] = {}
    for model in DELETE_ORDER:
        stmt = (
            select(func.count())
            .select_from(model)
            .where(model.data_source == demo_source_marker)
        )
        counts[model.__tablename__] = int(session.execute(stmt).scalar_one() or 0)
    return counts


def cleanup_demo_data(
    session: Session,
    demo_source_marker: str,
    dry_run: bool = False,
) -> dict[str, int]:
    """Delete ONLY records matching demo_source_marker in child-to-parent order."""
    if not demo_source_marker or not demo_source_marker.strip():
        raise ValueError("demo_source_marker must be a non-empty string.")

    counts = count_demo_records(session, demo_source_marker)
    total = sum(counts.values())

    if dry_run:
        logger.info(
            "Dry run: would delete %d demo records for data_source=%r.",
            total,
            demo_source_marker,
        )
        return counts

    if total == 0:
        logger.info("No demo records found for data_source=%r.", demo_source_marker)
        return counts

    deleted_counts: dict[str, int] = {}
    for model in DELETE_ORDER:
        stmt = delete(model).where(model.data_source == demo_source_marker)
        result = session.execute(stmt)
        deleted_counts[model.__tablename__] = int(result.rowcount or 0)

    logger.info(
        "Deleted %d demo records across %d tables for data_source=%r.",
        sum(deleted_counts.values()),
        len(deleted_counts),
        demo_source_marker,
    )
    return deleted_counts


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(
        description="Safely delete ONLY demo Hospital OPD records matching data_source marker."
    )
    parser.add_argument(
        "--connection",
        help="Laravel-style DB connection (pgsql, mysql, sqlite, sqlsrv).",
    )
    parser.add_argument(
        "--database",
        help="Override target database name (or SQLite file path) for the hospital domain.",
    )
    parser.add_argument(
        "--marker",
        help="Demo data_source marker to delete (defaults to DEMO_SOURCE_MARKER).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview demo record counts without deleting anything.",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Skip interactive confirmation prompt.",
    )
    parser.add_argument(
        "--allow-prod-name",
        action="store_true",
        help="Allow running even if database name contains 'prod' or 'production'.",
    )
    args = parser.parse_args(argv)

    cfg = GeneratorConfig.from_env(
        connection=args.connection,
        database=args.database,
        demo_source_marker=args.marker,
        allow_production_db=args.allow_prod_name,
    )
    engine = get_hospital_engine(
        cfg.connection,
        database=cfg.database,
        allow_production_db=cfg.allow_production_db,
    )
    test_connection(engine)
    init_schema(engine)

    with session_scope(engine) as session:
        preview = count_demo_records(session, cfg.demo_source_marker)
        total = sum(preview.values())
        print(f"Demo records matching data_source={cfg.demo_source_marker!r}: {total}")
        for table_name, cnt in reversed(list(preview.items())):
            print(f"  - {table_name}: {cnt}")

        if args.dry_run or total == 0:
            return 0

        if not args.yes:
            reply = input(
                f"Delete these {total} demo records (non-demo rows untouched)? [y/N]: "
            ).strip()
            if reply.lower() not in ("y", "yes"):
                print("Cleanup aborted.")
                return 1

        deleted = cleanup_demo_data(session, cfg.demo_source_marker, dry_run=False)
        print(f"Cleanup complete. Removed {sum(deleted.values())} demo records.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
