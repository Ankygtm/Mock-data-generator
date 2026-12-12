"""Tests for Nepal Mediciti AI Self Health Checkup generator, scoring, and isolation."""

from __future__ import annotations

import json
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from hospital_data.models import Base, Department
from hospital_data.self_checkup.cleanup import (
    cleanup_self_checkup_data,
    count_self_checkup_records,
)
from hospital_data.self_checkup.generate_self_checkup_data import populate_self_checkup_data
from hospital_data.self_checkup.models import (
    SHC_DATA_SOURCE,
    ShcAssessment,
    ShcHealthProblem,
    ShcQuestion,
    ShcRedFlagRule,
    ShcScoringConfig,
)
from hospital_data.self_checkup.scoring import evaluate_assessment
from hospital_data.self_checkup.validator import validate_self_checkup_data


@pytest.fixture()
def seeded_db():
    """Isolated SQLite DB containing real-style departments plus self-checkup mock data."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    dept_names = [
        "Internal Medicine and Endocrinology",
        "Cardiology",
        "Neurology",
        "Gastroenterology, Hepatology and Endoscopy",
        "Pulmonary, Critical Care & Sleep Medicine",
        "Orthopaedic Surgery",
        "Dermato-Venereology & Cosmetology",
        "Obstetrics and Gynaecology",
        "Psychiatry and Clinical Psychology",
        "Emergency Medicine And Pre-Hospital Care",
    ]
    with SessionLocal() as db:
        for idx, name in enumerate(dept_names, start=1):
            db.add(
                Department(
                    department_code=f"NMC-DEPT-{idx:03d}",
                    name=name,
                    description=f"Department of {name}",
                    is_active=True,
                    data_source="DEMO_SYNTHETIC_HOSPITAL_OPD",
                )
            )
        db.flush()
        populate_self_checkup_data(db, seed=42, num_patients=24, marker=SHC_DATA_SOURCE)
        db.commit()

    yield SessionLocal
    engine.dispose()


def test_full_validation_passes_and_is_reproducible(seeded_db) -> None:
    with seeded_db() as db:
        report = validate_self_checkup_data(db, marker=SHC_DATA_SOURCE)
        assert report.passed, [c for c in report.checks if not c.passed]
        assert report.table_counts["shc_problem_categories"] == 9
        assert report.table_counts["shc_health_problems"] == 18
        assert report.table_counts["shc_questionnaires"] == 18
        assert report.table_counts["shc_patient_profiles"] == 24
        assert report.table_counts["shc_assessments"] == 24

        joint_prob = db.execute(
            select(ShcHealthProblem).where(ShcHealthProblem.problem_code == "SHC-PROB-12")
        ).scalar_one()
        assert "ghuda dukhxa" in json.loads(joint_prob.trigger_keywords_json)

        abd_prob = db.execute(
            select(ShcHealthProblem).where(ShcHealthProblem.problem_code == "SHC-PROB-08")
        ).scalar_one()
        assert "pet gududud hunxa" in json.loads(abd_prob.trigger_keywords_json)


def test_red_flag_not_neutralized_by_low_score_and_missing_excluded(seeded_db) -> None:
    with seeded_db() as db:
        # Pick Chest Discomfort scoring config & questions
        q_list = list(
            db.execute(
                select(ShcQuestion)
                .where(ShcQuestion.question_code.like("SHC-Q-03-%"))
                .order_by(ShcQuestion.sequence_order.asc())
            )
            .scalars()
            .all()
        )
        assert len(q_list) == 12
        opts_by_q = {q.id: q.options for q in q_list}
        rf_by_q = {q.id: q.red_flag_rules for q in q_list}
        sc = db.execute(
            select(ShcScoringConfig).where(ShcScoringConfig.config_code == "SHC-SC-03")
        ).scalar_one()

        # Case A: Missing optional questions excluded from denominator (not treated as 0-risk)
        ans_a = {
            "SHC-Q-03-01": {"raw_answer": "self_adult"},
            "SHC-Q-03-02": {"raw_answer": ["none"]},
            "SHC-Q-03-03": {"raw_answer": "gt_1_month"},  # 4 * 1.5 = 6
            "SHC-Q-03-04": {"raw_answer": "rare"},  # 0.5 * 1.75 = 0.88
            "SHC-Q-03-05": {"raw_answer": 1},  # 0 * 2.5 = 0
            "SHC-Q-03-06": {"raw_answer": "improving"},  # 0 * 2.0 = 0
            "SHC-Q-03-07": {"raw_answer": ["none"]},  # 0 * 2.25 = 0
            "SHC-Q-03-08": {"answer_status": "missing", "raw_answer": None},  # skipped!
            "SHC-Q-03-09": {"raw_answer": "none"},  # 0 * 1.75 = 0
            "SHC-Q-03-10": {"answer_status": "inapplicable", "raw_answer": "unsure"},  # excluded!
            "SHC-Q-03-11": {"raw_answer": "low_risk"},  # 0 * 1.25 = 0
            "SHC-Q-03-12": {"answer_status": "missing", "raw_answer": None},  # skipped!
        }
        res_a = evaluate_assessment(
            q_list, opts_by_q, rf_by_q, ans_a, json.loads(sc.result_categories_json)
        )
        assert res_a.missing_response_count == 2
        assert res_a.inapplicable_response_count == 1
        assert res_a.answered_max_weighted_score < Decimal(str(sc.max_possible_score))
        resp_8 = next(r for r in res_a.evaluated_responses if r.question_code == "SHC-Q-03-08")
        assert resp_8.raw_score is None and resp_8.weighted_score is None

        # Case B: Triggering red flag stops questionnaire early & enforces Urgent safety escalation
        ans_rf = {
            "SHC-Q-03-01": {"raw_answer": "self_adult"},
            "SHC-Q-03-02": {"raw_answer": ["severe_chest_pain"]},
            "SHC-Q-03-03": {"raw_answer": "lt_24h"},
        }
        res_rf = evaluate_assessment(
            q_list, opts_by_q, rf_by_q, ans_rf, json.loads(sc.result_categories_json)
        )
        assert res_rf.has_red_flag is True
        assert res_rf.stopped_early_for_safety is True
        assert res_rf.assessment_category == "Urgent safety escalation"
        assert "1134" in res_rf.suggested_next_steps


def test_cleanup_preserves_existing_hospital_departments(seeded_db) -> None:
    with seeded_db() as db:
        before_depts = db.execute(select(func.count(Department.id))).scalar_one()
        assert before_depts == 10

        cleanup_self_checkup_data(db, marker=SHC_DATA_SOURCE, dry_run=False)
        db.commit()

        after_counts = count_self_checkup_records(db, marker=SHC_DATA_SOURCE)
        assert sum(after_counts.values()) == 0
        after_depts = db.execute(select(func.count(Department.id))).scalar_one()
        assert after_depts == 10
