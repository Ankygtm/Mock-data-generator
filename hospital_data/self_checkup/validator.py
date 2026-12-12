"""Validator for AI Self Health Checkup weights, scoring configs, red flags, and reproducibility."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from hospital_data.config import GeneratorConfig
from hospital_data.database import get_hospital_engine, session_scope, test_connection
from hospital_data.models import Department, Patient
from hospital_data.self_checkup.models import (
    SHC_DATA_SOURCE,
    SHC_MODEL_ORDER,
    ShcAnswerOption,
    ShcAssessment,
    ShcDepartmentMapping,
    ShcHealthProblem,
    ShcPatientProfile,
    ShcProblemCategory,
    ShcQuestion,
    ShcQuestionResponse,
    ShcQuestionnaire,
    ShcRedFlagRule,
    ShcScoringConfig,
)
from hospital_data.self_checkup.scoring import evaluate_assessment

logger = logging.getLogger(__name__)


@dataclass
class ShcCheckResult:
    name: str
    passed: bool
    details: str


@dataclass
class ShcValidationReport:
    passed: bool
    checks: list[ShcCheckResult] = field(default_factory=list)
    table_counts: dict[str, int] = field(default_factory=dict)
    outcome_distribution: dict[str, int] = field(default_factory=dict)


def _fetch_by_marker(session: Session, model: Any, marker: str) -> list[Any]:
    return list(
        session.execute(select(model).where(model.data_source == marker)).scalars().all()
    )


def validate_self_checkup_data(
    session: Session,
    marker: str = SHC_DATA_SOURCE,
) -> ShcValidationReport:
    """Run all 12 structural, clinical-safety, and reproducibility checks."""
    table_counts: dict[str, int] = {}
    for model in SHC_MODEL_ORDER:
        cnt = session.execute(
            select(func.count()).select_from(model).where(model.data_source == marker)
        ).scalar_one()
        table_counts[model.__tablename__] = int(cnt or 0)

    categories = _fetch_by_marker(session, ShcProblemCategory, marker)
    problems = _fetch_by_marker(session, ShcHealthProblem, marker)
    questionnaires = _fetch_by_marker(session, ShcQuestionnaire, marker)
    questions = _fetch_by_marker(session, ShcQuestion, marker)
    options = _fetch_by_marker(session, ShcAnswerOption, marker)
    red_flags = _fetch_by_marker(session, ShcRedFlagRule, marker)
    scoring_configs = _fetch_by_marker(session, ShcScoringConfig, marker)
    dept_mappings = _fetch_by_marker(session, ShcDepartmentMapping, marker)
    profiles = _fetch_by_marker(session, ShcPatientProfile, marker)
    assessments = _fetch_by_marker(session, ShcAssessment, marker)
    responses = _fetch_by_marker(session, ShcQuestionResponse, marker)

    real_dept_ids = set(session.execute(select(Department.id)).scalars().all())
    real_pat_ids = set(session.execute(select(Patient.id)).scalars().all())

    cat_by_id = {c.id: c for c in categories}
    prob_by_id = {p.id: p for p in problems}
    qnr_by_id = {q.id: q for q in questionnaires}
    q_by_id = {q.id: q for q in questions}
    sc_by_id = {s.id: s for s in scoring_configs}
    prof_by_id = {p.id: p for p in profiles}
    asm_by_id = {a.id: a for a in assessments}

    questions_by_qnr: dict[int, list[ShcQuestion]] = defaultdict(list)
    for q in questions:
        questions_by_qnr[q.questionnaire_id].append(q)

    opts_by_q: dict[int, list[ShcAnswerOption]] = defaultdict(list)
    for o in options:
        opts_by_q[o.question_id].append(o)

    rf_by_q: dict[int, list[ShcRedFlagRule]] = defaultdict(list)
    for r in red_flags:
        rf_by_q[r.question_id].append(r)

    resps_by_asm: dict[int, list[ShcQuestionResponse]] = defaultdict(list)
    for r in responses:
        resps_by_asm[r.assessment_id].append(r)

    checks: list[ShcCheckResult] = []

    # 1. Minimum counts across all 11 tables
    empty = [tbl for tbl, cnt in table_counts.items() if cnt == 0]
    counts_ok = (
        len(empty) == 0
        and len(categories) >= 9
        and len(problems) >= 18
        and len(questionnaires) >= 18
        and len(profiles) >= 20
        and len(assessments) >= 20
    )
    checks.append(
        ShcCheckResult(
            name="1. Required entity & patient counts",
            passed=counts_ok,
            details=(
                f"categories={len(categories)}, problems={len(problems)}, questionnaires={len(questionnaires)}, "
                f"profiles={len(profiles)}, assessments={len(assessments)}."
                if counts_ok
                else f"Insufficient counts or empty tables: {empty}"
            ),
        )
    )

    # 2. 10-15 questions per questionnaire and all 6 question types represented
    bad_q_counts = [
        qnr.questionnaire_code
        for qnr in questionnaires
        if not (10 <= len(questions_by_qnr[qnr.id]) <= 15)
    ]
    seen_q_types = {q.question_type for q in questions}
    expected_q_types = {
        "single_choice",
        "multiple_choice",
        "yes_no",
        "numeric_input",
        "rating_scale",
        "duration_selection",
    }
    missing_q_types = expected_q_types - seen_q_types
    checks.append(
        ShcCheckResult(
            name="2. Questionnaire length (10-15) & question types",
            passed=len(bad_q_counts) == 0 and len(missing_q_types) == 0,
            details=(
                "Every questionnaire has 10-15 questions and all 6 question types are present."
                if not bad_q_counts and not missing_q_types
                else f"Bad counts: {bad_q_counts}, missing types: {sorted(missing_q_types)}"
            ),
        )
    )

    # 3. Foreign key integrity (including real hospital departments & patients)
    fk_errors: list[str] = []
    for p in problems:
        if p.category_id not in cat_by_id:
            fk_errors.append(p.problem_code)
    for qnr in questionnaires:
        if qnr.problem_id not in prob_by_id or qnr.category_id not in cat_by_id:
            fk_errors.append(qnr.questionnaire_code)
    for q in questions:
        if q.questionnaire_id not in qnr_by_id:
            fk_errors.append(q.question_code)
    for o in options:
        if o.question_id not in q_by_id:
            fk_errors.append(o.option_code)
    for r in red_flags:
        if r.problem_id not in prob_by_id or r.question_id not in q_by_id:
            fk_errors.append(r.rule_code)
    for sc in scoring_configs:
        if sc.problem_id not in prob_by_id or sc.questionnaire_id not in qnr_by_id:
            fk_errors.append(sc.config_code)
    for dm in dept_mappings:
        if dm.problem_id not in prob_by_id or dm.department_id not in real_dept_ids:
            fk_errors.append(dm.mapping_code)
    for pf in profiles:
        if pf.patient_id is not None and pf.patient_id not in real_pat_ids:
            fk_errors.append(pf.profile_code)
    for asm in assessments:
        if (
            asm.profile_id not in prof_by_id
            or asm.problem_id not in prob_by_id
            or asm.questionnaire_id not in qnr_by_id
            or asm.scoring_config_id not in sc_by_id
            or (asm.patient_id is not None and asm.patient_id not in real_pat_ids)
            or (
                asm.recommended_department_id is not None
                and asm.recommended_department_id not in real_dept_ids
            )
        ):
            fk_errors.append(asm.assessment_code)
    for resp in responses:
        if resp.assessment_id not in asm_by_id or resp.question_id not in q_by_id:
            fk_errors.append(resp.response_code)

    checks.append(
        ShcCheckResult(
            name="3. Foreign key & hospital reference integrity",
            passed=len(fk_errors) == 0,
            details=(
                "All shc_* foreign keys and hospital department/patient links are valid."
                if not fk_errors
                else f"{len(fk_errors)} FK errors (e.g., {fk_errors[0]})"
            ),
        )
    )

    # 4. Unscored demographic & safety questions have weight == 0
    unscored_errors = [
        q.question_code
        for q in questions
        if q.question_domain in ("demographic", "safety_red_flag")
        and (q.is_scored or Decimal(str(q.question_weight)) != Decimal("0"))
    ]
    checks.append(
        ShcCheckResult(
            name="4. Unscored demographic & safety screening questions",
            passed=len(unscored_errors) == 0,
            details=(
                "All demographic and safety screening questions have is_scored=False and weight=0."
                if not unscored_errors
                else f"{len(unscored_errors)} unscored questions improperly weighted"
            ),
        )
    )

    # 5. Scored question weights, max_weighted_score consistency, & DEMO_ONLY label
    weight_errors = [
        q.question_code
        for q in questions
        if q.is_scored
        and (
            Decimal(str(q.question_weight)) <= 0
            or Decimal(str(q.max_weighted_score))
            != (Decimal(str(q.max_raw_score)) * Decimal(str(q.question_weight))).quantize(
                Decimal("0.01")
            )
            or "DEMO_ONLY" not in q.weight_label
        )
    ]
    checks.append(
        ShcCheckResult(
            name="5. Scored question weights & DEMO_ONLY labelling",
            passed=len(weight_errors) == 0,
            details=(
                f"All {sum(1 for q in questions if q.is_scored)} scored questions have valid DEMO_ONLY weights."
                if not weight_errors
                else f"{len(weight_errors)} scored questions failed weight check"
            ),
        )
    )

    # 6. Scoring configuration totals & DEMO_ONLY labels
    sc_errors: list[str] = []
    for sc in scoring_configs:
        expected_max = sum(
            Decimal(str(q.max_weighted_score))
            for q in questions_by_qnr[sc.questionnaire_id]
            if q.is_scored
        ).quantize(Decimal("0.01"))
        if (
            Decimal(str(sc.min_possible_score)) != Decimal("0.00")
            or Decimal(str(sc.max_possible_score)) != expected_max
            or "DEMO_ONLY" not in sc.config_label
        ):
            sc_errors.append(sc.config_code)
    checks.append(
        ShcCheckResult(
            name="6. Scoring configuration ranges & labels",
            passed=len(sc_errors) == 0,
            details=(
                f"All {len(scoring_configs)} scoring configs match sum of question max_weighted_score."
                if not sc_errors
                else f"Scoring config mismatches: {sc_errors}"
            ),
        )
    )

    # 7. Red-flag rules configuration
    rf_errors = [
        r.rule_code
        for r in red_flags
        if q_by_id.get(r.question_id) is None
        or q_by_id[r.question_id].question_domain != "safety_red_flag"
        or "DEMO_ONLY" not in r.rule_label
        or not r.patient_guidance.strip()
    ]
    checks.append(
        ShcCheckResult(
            name="7. Red-flag rule configuration",
            passed=len(rf_errors) == 0 and len(red_flags) >= 18,
            details=(
                f"All {len(red_flags)} red-flag rules properly attached with DEMO_ONLY label and guidance."
                if not rf_errors and len(red_flags) >= 18
                else f"Red flag errors: {rf_errors}"
            ),
        )
    )

    # 8. Red flags never neutralized by low numerical score
    rf_override_errors = [
        asm.assessment_code
        for asm in assessments
        if asm.has_red_flag and asm.assessment_category != "Urgent safety escalation"
    ]
    checks.append(
        ShcCheckResult(
            name="8. Red flags never neutralized by numerical score",
            passed=len(rf_override_errors) == 0,
            details=(
                "Every assessment with triggered red flags resolves to 'Urgent safety escalation'."
                if not rf_override_errors
                else f"Red flag override failed on: {rf_override_errors}"
            ),
        )
    )

    # 9. Missing/inapplicable responses never treated as 0-risk scores
    missing_score_errors = [
        r.response_code
        for r in responses
        if r.answer_status in ("missing", "inapplicable", "not_reached_stopped")
        and (r.raw_score is not None or r.weighted_score is not None)
    ]
    checks.append(
        ShcCheckResult(
            name="9. Missing/inapplicable answers excluded (NULL score)",
            passed=len(missing_score_errors) == 0,
            details=(
                "All missing, inapplicable, and stopped-early answers carry NULL scores."
                if not missing_score_errors
                else f"{len(missing_score_errors)} skipped answers improperly scored"
            ),
        )
    )

    # 10. 100% deterministic assessment reproducibility from stored answers + config
    repro_errors: list[str] = []
    for asm in assessments:
        sc = sc_by_id[asm.scoring_config_id]
        qnr_questions = questions_by_qnr[asm.questionnaire_id]
        stored_resps = resps_by_asm[asm.id]
        answers_map: dict[str, dict[str, Any]] = {}
        for r in stored_resps:
            q_obj = q_by_id[r.question_id]
            raw_val = json.loads(r.raw_answer_json) if r.raw_answer_json is not None else None
            answers_map[q_obj.question_code] = {
                "answer_status": r.answer_status,
                "raw_answer": raw_val,
            }
        re_eval = evaluate_assessment(
            questions=qnr_questions,
            options_by_question_id=opts_by_q,
            red_flags_by_question_id=rf_by_q,
            answers_by_question_code=answers_map,
            result_categories=json.loads(sc.result_categories_json),
        )
        if (
            re_eval.weighted_score != Decimal(str(asm.weighted_score))
            or re_eval.answered_max_weighted_score != Decimal(str(asm.answered_max_weighted_score))
            or re_eval.normalized_score
            != (Decimal(str(asm.normalized_score)) if asm.normalized_score is not None else None)
            or re_eval.has_red_flag != asm.has_red_flag
            or re_eval.assessment_category != asm.assessment_category
        ):
            repro_errors.append(asm.assessment_code)

    checks.append(
        ShcCheckResult(
            name="10. Deterministic assessment reproducibility",
            passed=len(repro_errors) == 0,
            details=(
                f"Recomputed all {len(assessments)} assessments from stored answers & config with 100% match."
                if not repro_errors
                else f"Reproducibility mismatch on: {repro_errors}"
            ),
        )
    )

    # 11. Varied assessment outcomes + missing/inapplicable coverage
    outcome_dist: dict[str, int] = defaultdict(int)
    for asm in assessments:
        outcome_dist[asm.assessment_category] += 1
    expected_outcomes = {
        "Lower concern",
        "Moderate concern",
        "Higher concern",
        "Urgent safety escalation",
    }
    missing_outcomes = expected_outcomes - set(outcome_dist.keys())
    has_missing_or_inapp = any(
        asm.missing_response_count > 0 or asm.inapplicable_response_count > 0
        for asm in assessments
    )
    checks.append(
        ShcCheckResult(
            name="11. Assessment outcome diversity & missing-answer cases",
            passed=len(missing_outcomes) == 0 and has_missing_or_inapp,
            details=(
                f"Outcome distribution: {dict(outcome_dist)}; missing/inapplicable handling verified."
                if not missing_outcomes and has_missing_or_inapp
                else f"Missing outcomes: {sorted(missing_outcomes)}, missing_case={has_missing_or_inapp}"
            ),
        )
    )

    # 12. Every problem has at least one real department mapping
    mapped_probs = {dm.problem_id for dm in dept_mappings}
    unmapped = [p.problem_code for p in problems if p.id not in mapped_probs]
    checks.append(
        ShcCheckResult(
            name="12. Problem-to-department mapping coverage",
            passed=len(unmapped) == 0,
            details=(
                f"All {len(problems)} health problems mapped to real active hospital departments."
                if not unmapped
                else f"Unmapped problems: {unmapped}"
            ),
        )
    )

    return ShcValidationReport(
        passed=all(c.passed for c in checks),
        checks=checks,
        table_counts=table_counts,
        outcome_distribution=dict(outcome_dist),
    )


def print_shc_validation_report(report: ShcValidationReport) -> None:
    print("\n=== Self Health Checkup Validation Report ===")
    for chk in report.checks:
        tag = "PASS" if chk.passed else "FAIL"
        print(f"  [{tag}] {chk.name}: {chk.details}")
    print("\n=== Self Health Checkup Table Counts ===")
    for tbl, cnt in report.table_counts.items():
        print(f"  - {tbl}: {cnt}")


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(description="Validate AI Self Health Checkup mock data.")
    parser.add_argument("--connection", help="Laravel-style DB connection.")
    parser.add_argument("--database", help="Override target database name.")
    parser.add_argument("--marker", default=SHC_DATA_SOURCE)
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

    with session_scope(engine) as session:
        report = validate_self_checkup_data(session, marker=args.marker)
        print_shc_validation_report(report)
        return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
