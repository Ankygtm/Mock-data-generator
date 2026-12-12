"""Safe demo-only cleanup for AI Self Health Checkup tables (leaves OPD data untouched)."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from hospital_data.config import GeneratorConfig
from hospital_data.database import (
    get_hospital_engine,
    init_schema,
    session_scope,
    test_connection,
)
from hospital_data.self_checkup.models import SHC_DATA_SOURCE, SHC_DELETE_ORDER

logger = logging.getLogger(__name__)


def count_self_checkup_records(
    session: Session,
    marker: str = SHC_DATA_SOURCE,
) -> dict[str, int]:
    """Count rows matching marker across all 11 shc_* tables."""
    counts: dict[str, int] = {}
    for model in SHC_DELETE_ORDER:
        cnt = session.execute(
            select(func.count()).select_from(model).where(model.data_source == marker)
        ).scalar_one()
        counts[model.__tablename__] = int(cnt or 0)
    return counts


def cleanup_self_checkup_data(
    session: Session,
    marker: str = SHC_DATA_SOURCE,
    dry_run: bool = False,
) -> dict[str, int]:
    """Delete ONLY self-checkup demo rows matching marker in child-to-parent order."""
    if not marker or not marker.strip():
        raise ValueError("marker must be a non-empty string.")

    counts = count_self_checkup_records(session, marker)
    total = sum(counts.values())
    if dry_run or total == 0:
        logger.info(
            "Self-checkup cleanup (%s): %d rows for data_source=%r.",
            "dry-run" if dry_run else "nothing to delete",
            total,
            marker,
        )
        return counts

    deleted: dict[str, int] = {}
    for model in SHC_DELETE_ORDER:
        res = session.execute(delete(model).where(model.data_source == marker))
        deleted[model.__tablename__] = int(res.rowcount or 0)

    logger.info(
        "Deleted %d self-checkup demo rows across %d tables for data_source=%r.",
        sum(deleted.values()),
        len(deleted),
        marker,
    )
    return deleted


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(
        description="Safely delete ONLY AI Self Health Checkup mock records (preserves OPD & real data)."
    )
    parser.add_argument("--connection", help="Laravel-style DB connection name.")
    parser.add_argument("--database", help="Override target database name.")
    parser.add_argument("--marker", default=SHC_DATA_SOURCE, help="data_source marker.")
    parser.add_argument("--dry-run", action="store_true", help="Preview counts without deleting.")
    parser.add_argument("--yes", action="store_true", help="Skip confirmation prompt.")
    parser.add_argument("--allow-prod-name", action="store_true")
    args = parser.parse_args(argv)

    cfg = GeneratorConfig.from_env(
        connection=args.connection,
        database=args.database,
        allow_production_db=args.allow_prod_name or None,
    )
    engine = get_hospital_engine(
        cfg.connection,
        database=cfg.database,
        allow_production_db=cfg.allow_production_db,
    )
    test_connection(engine)
    init_schema(engine)

    with session_scope(engine) as session:
        preview = count_self_checkup_records(session, args.marker)
        total = sum(preview.values())
        print(f"Self-checkup mock records matching data_source={args.marker!r}: {total}")
        for tbl, cnt in reversed(list(preview.items())):
            print(f"  - {tbl}: {cnt}")

        if args.dry_run or total == 0:
            return 0

        if not args.yes:
            reply = input(f"Delete these {total} self-checkup mock records? [y/N]: ").strip()
            if reply.lower() not in ("y", "yes"):
                print("Aborted.")
                return 1

        cleanup_self_checkup_data(session, args.marker, dry_run=False)
        print("Self-checkup cleanup complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
