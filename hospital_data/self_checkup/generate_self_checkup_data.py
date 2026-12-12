"""Deterministic, idempotent generator for Nepal Mediciti AI Self Health Checkup mock data."""

from __future__ import annotations

import argparse
import json
import logging
import random
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from sqlalchemy import select
from sqlalchemy.orm import Session

# Import self_checkup.models before init_schema so Base.metadata includes all shc_* tables
import hospital_data.self_checkup.models  # noqa: F401
from hospital_data.config import GeneratorConfig
from hospital_data.database import (
    get_hospital_engine,
    init_schema,
    session_scope,
    test_connection,
)
from hospital_data.models import Department, Patient
from hospital_data.self_checkup.catalog import (
    CATEGORIES_CATALOG,
    MOCK_PATIENT_PERSONAS,
    PROBLEMS_CATALOG,
    build_questions_for_problem,
)
from hospital_data.self_checkup.cleanup import (
    cleanup_self_checkup_data,
    count_self_checkup_records,
)
from hospital_data.self_checkup.models import (
    SHC_DATA_SOURCE,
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
from hospital_data.self_checkup.scoring import DEFAULT_RESULT_CATEGORIES, evaluate_assessment
from hospital_data.self_checkup.validator import (
    print_shc_validation_report,
    validate_self_checkup_data,
)

logger = logging.getLogger(__name__)


def _resolve_hospital_department(
    session: Session,
    target_name: str,
) -> Optional[Department]:
    """Match an existing active hospital department by exact or keyword match."""
    active_depts = list(
        session.execute(
            select(Department).where(Department.is_active.is_(True)).order_by(Department.id.asc())
        )
        .scalars()
        .all()
    )
    if not active_depts:
        active_depts = list(
            session.execute(select(Department).order_by(Department.id.asc())).scalars().all()
        )
    if not active_depts:
        return None

    low_target = target_name.lower()
    for dept in active_depts:
        if dept.name.lower() == low_target:
            return dept
    for dept in active_depts:
        if low_target in dept.name.lower() or dept.name.lower() in low_target:
            return dept

    tokens = [t for t in low_target.replace("&", " ").split() if len(t) >= 4]
    for dept in active_depts:
        d_low = dept.name.lower()
        if any(tok in d_low for tok in tokens):
            return dept
    return active_depts[0]


def _pick_mock_answers(
    rng: random.Random,
    scenario: str,
    questions: list[ShcQuestion],
    options_by_q_id: dict[int, list[ShcAnswerOption]],
    red_flags_by_q_id: dict[int, list[ShcRedFlagRule]],
    skip_optional: bool,
    use_inapplicable: bool,
) -> dict[str, dict[str, Any]]:
    """Build deterministic patient responses for lower, moderate, higher, or red-flag scenarios."""
    answers: dict[str, dict[str, Any]] = {}

    for q in sorted(questions, key=lambda item: item.sequence_order):
        q_code = q.question_code
        opts = sorted(options_by_q_id.get(q.id, []), key=lambda o: o.option_order)

        if q.question_domain == "demographic":
            answers[q_code] = {"raw_answer": opts[0].option_value}
            continue

        if q.question_domain == "safety_red_flag":
            if scenario in ("red_flag_low_score", "red_flag_high_score"):
                rules = red_flags_by_q_id.get(q.id, [])
                if rules:
                    trig = rules[0].trigger_answer_value.split(",")[0].strip()
                    answers[q_code] = {"raw_answer": [trig]}
                else:
                    answers[q_code] = {"raw_answer": [opts[0].option_value]}
            else:
                answers[q_code] = {"raw_answer": ["none"]}
            continue

        if skip_optional and not q.is_required and q.question_domain in ("numeric_measure", "family_history"):
            answers[q_code] = {"answer_status": "missing", "raw_answer": None}
            continue

        if use_inapplicable and q.allow_inapplicable:
            inapp = [o for o in opts if o.is_inapplicable_choice]
            if inapp:
                answers[q_code] = {
                    "answer_status": "inapplicable",
                    "raw_answer": inapp[0].option_value,
                }
                continue

        # Choose target tier for scored questions
        # Notice red_flag_low_score intentionally keeps scored answers LOW to verify non-neutralization
        tier = (
            "lower"
            if scenario in ("lower", "red_flag_low_score")
            else ("higher" if scenario in ("higher", "red_flag_high_score") else "moderate")
        )

        scored_opts = [o for o in opts if not o.is_inapplicable_choice and o.answer_score is not None]

        if q.question_type in ("single_choice", "duration_selection", "yes_no"):
            sorted_opts = sorted(scored_opts, key=lambda o: float(o.answer_score or 0))
            if not sorted_opts:
                answers[q_code] = {"raw_answer": opts[0].option_value}
            elif tier == "lower":
                answers[q_code] = {"raw_answer": sorted_opts[0].option_value}
            elif tier == "moderate":
                mid = sorted_opts[min(len(sorted_opts) - 1, len(sorted_opts) // 2)]
                answers[q_code] = {"raw_answer": mid.option_value}
            else:
                answers[q_code] = {"raw_answer": sorted_opts[-1].option_value}

        elif q.question_type == "rating_scale":
            if tier == "lower":
                answers[q_code] = {"raw_answer": rng.choice([1, 2])}
            elif tier == "moderate":
                answers[q_code] = {"raw_answer": 3}
            else:
                answers[q_code] = {"raw_answer": rng.choice([4, 5])}

        elif q.question_type == "multiple_choice":
            non_zero = [o for o in scored_opts if float(o.answer_score or 0) > 0]
            zero_opts = [o for o in scored_opts if float(o.answer_score or 0) == 0]
            if tier == "lower":
                chosen = [zero_opts[0].option_value] if zero_opts else [scored_opts[0].option_value]
            elif tier == "moderate":
                chosen = [non_zero[0].option_value] if non_zero else [scored_opts[0].option_value]
            else:
                chosen = [o.option_value for o in non_zero[:3]] or [scored_opts[-1].option_value]
            answers[q_code] = {"raw_answer": chosen}

        elif q.question_type == "numeric_input":
            sorted_bands = sorted(scored_opts, key=lambda o: float(o.answer_score or 0))
            target_band = (
                sorted_bands[0]
                if tier == "lower"
                else (sorted_bands[len(sorted_bands) // 2] if tier == "moderate" else sorted_bands[-1])
            )
            r_min = float(target_band.range_min if target_band.range_min is not None else 0.0)
            r_max = float(target_band.range_max if target_band.range_max is not None else r_min + 1.0)
            mid_val = round((r_min + r_max) / 2.0, 1)
            answers[q_code] = {"raw_answer": mid_val}

    return answers


def populate_self_checkup_data(
    session: Session,
    seed: int = 42,
    num_patients: int = 28,
    marker: str = SHC_DATA_SOURCE,
) -> dict[str, int]:
    """Generate and persist all 11 Self Health Checkup tables inside an active transaction."""
    rng = random.Random(seed)
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)

    # 1. Categories
    categories_by_name: dict[str, ShcProblemCategory] = {}
    for cat_spec in CATEGORIES_CATALOG:
        cat = ShcProblemCategory(
            category_code=cat_spec["code"],
            name=cat_spec["name"],
            description=cat_spec["description"],
            display_order=cat_spec["display_order"],
            is_active=True,
            data_source=marker,
        )
        session.add(cat)
        categories_by_name[cat.name] = cat
    session.flush()

    # 2. Problems, Questionnaires, Questions, Options, Red Flags, Scoring Configs, Dept Mappings
    problems: list[ShcHealthProblem] = []
    qnr_by_prob_id: dict[int, ShcQuestionnaire] = {}
    questions_by_prob_id: dict[int, list[ShcQuestion]] = {}
    options_by_q_id: dict[int, list[ShcAnswerOption]] = {}
    red_flags_by_q_id: dict[int, list[ShcRedFlagRule]] = {}
    scoring_by_prob_id: dict[int, ShcScoringConfig] = {}
    dept_map_by_prob_id: dict[int, list[ShcDepartmentMapping]] = {}

    rf_seq = 0
    map_seq = 0

    for p_idx, p_spec in enumerate(PROBLEMS_CATALOG, start=1):
        cat = categories_by_name[p_spec["category"]]
        problem = ShcHealthProblem(
            problem_code=p_spec["code"],
            category_id=cat.id,
            name=p_spec["name"],
            description=p_spec["description"],
            trigger_keywords_json=json.dumps(p_spec["keywords"]),
            applicable_sex=p_spec["applicable_sex"],
            is_active=True,
            data_source=marker,
        )
        session.add(problem)
        session.flush()
        problems.append(problem)

        qnr = ShcQuestionnaire(
            questionnaire_code=f"SHC-QNR-{p_idx:02d}",
            problem_id=problem.id,
            category_id=cat.id,
            name=f"{p_spec['name']} Self Health Checkup Questionnaire",
            description=f"DEMO_ONLY problem-specific checkup for {p_spec['name']}.",
            patient_instructions=(
                "Please answer these questions honestly based on how you feel today. "
                "Skip optional numeric/family items if unsure. If you experience any urgent "
                "warning sign, seek immediate emergency care (1134)."
            ),
            estimated_minutes=4,
            min_age=p_spec.get("min_age"),
            max_age=p_spec.get("max_age"),
            is_active=True,
            version="1.0.0-demo",
            clinical_approval_status="DEMO_ONLY_PENDING_CLINICAL_APPROVAL",
            data_source=marker,
        )
        session.add(qnr)
        session.flush()
        qnr_by_prob_id[problem.id] = qnr

        q_specs = build_questions_for_problem(p_spec)
        q_objs: list[ShcQuestion] = []
        weights_map: dict[str, Any] = {}
        total_max_weighted = Decimal("0.00")

        for q_spec in q_specs:
            q_code = f"SHC-Q-{p_idx:02d}-{q_spec['seq']:02d}"
            q_weight = Decimal(str(q_spec["weight"])).quantize(Decimal("0.01"))
            max_raw = Decimal(str(q_spec["max_raw_score"])).quantize(Decimal("0.01"))
            max_weighted = (max_raw * q_weight).quantize(Decimal("0.01"))
            if q_spec["is_scored"]:
                total_max_weighted += max_weighted
                weights_map[q_code] = {
                    "domain": q_spec["domain"],
                    "weight": float(q_weight),
                    "max_raw_score": float(max_raw),
                    "max_weighted_score": float(max_weighted),
                    "label": "DEMO_ONLY",
                }

            q_obj = ShcQuestion(
                question_code=q_code,
                questionnaire_id=qnr.id,
                sequence_order=q_spec["seq"],
                question_text=q_spec["text"],
                question_type=q_spec["type"],
                question_domain=q_spec["domain"],
                is_scored=q_spec["is_scored"],
                question_weight=q_weight,
                scoring_method=q_spec["scoring_method"],
                max_raw_score=max_raw,
                max_weighted_score=max_weighted,
                clinical_relevance=q_spec["relevance"],
                is_required=q_spec["required"],
                allow_inapplicable=q_spec["allow_inapplicable"],
                numeric_unit=q_spec.get("numeric_unit"),
                numeric_min=(
                    Decimal(str(q_spec["numeric_min"]))
                    if q_spec.get("numeric_min") is not None
                    else None
                ),
                numeric_max=(
                    Decimal(str(q_spec["numeric_max"]))
                    if q_spec.get("numeric_max") is not None
                    else None
                ),
                weight_label="DEMO_ONLY",
                data_source=marker,
            )
            session.add(q_obj)
            session.flush()
            q_objs.append(q_obj)

            opts: list[ShcAnswerOption] = []
            for o_idx, o_spec in enumerate(q_spec["options"], start=1):
                opt = ShcAnswerOption(
                    option_code=f"SHC-OPT-{p_idx:02d}-{q_spec['seq']:02d}-{o_idx:02d}",
                    question_id=q_obj.id,
                    option_order=o_idx,
                    option_label=o_spec["label"],
                    option_value=o_spec["value"],
                    answer_score=(
                        Decimal(str(o_spec["score"])) if o_spec.get("score") is not None else None
                    ),
                    range_min=(
                        Decimal(str(o_spec["range_min"]))
                        if o_spec.get("range_min") is not None
                        else None
                    ),
                    range_max=(
                        Decimal(str(o_spec["range_max"]))
                        if o_spec.get("range_max") is not None
                        else None
                    ),
                    is_inapplicable_choice=bool(o_spec.get("inapplicable", False)),
                    score_label="DEMO_ONLY",
                    data_source=marker,
                )
                session.add(opt)
                opts.append(opt)
            session.flush()
            options_by_q_id[q_obj.id] = opts

            if "red_flag_rule" in q_spec:
                rf_seq += 1
                rf_spec = q_spec["red_flag_rule"]
                rf = ShcRedFlagRule(
                    rule_code=f"SHC-RF-{rf_seq:03d}",
                    problem_id=problem.id,
                    question_id=q_obj.id,
                    trigger_operator=rf_spec["operator"],
                    trigger_answer_value=rf_spec["trigger_value"],
                    safety_category=rf_spec["safety_category"],
                    escalation_priority=rf_spec["escalation_priority"],
                    patient_guidance=rf_spec["patient_guidance"],
                    stop_questionnaire=rf_spec["stop_questionnaire"],
                    rule_label="DEMO_ONLY",
                    data_source=marker,
                )
                session.add(rf)
                session.flush()
                red_flags_by_q_id[q_obj.id] = [rf]

        questions_by_prob_id[problem.id] = q_objs

        sc = ShcScoringConfig(
            config_code=f"SHC-SC-{p_idx:02d}",
            problem_id=problem.id,
            questionnaire_id=qnr.id,
            scoring_algorithm="WEIGHTED_SUM_EXCLUDING_MISSING_NORMALIZED_0_100",
            question_weights_json=json.dumps(weights_map),
            min_possible_score=Decimal("0.00"),
            max_possible_score=total_max_weighted.quantize(Decimal("0.01")),
            normalization_method="(weighted_score / answered_max_weighted_score) * 100",
            result_categories_json=json.dumps(DEFAULT_RESULT_CATEGORIES),
            config_label="DEMO_ONLY_REQUIRES_MEDICITI_CLINICAL_APPROVAL",
            data_source=marker,
        )
        session.add(sc)
        session.flush()
        scoring_by_prob_id[problem.id] = sc

        # Department mappings (primary + optional secondary)
        mappings_for_prob: list[ShcDepartmentMapping] = []
        primary_dept = _resolve_hospital_department(session, p_spec["primary_department"])
        if primary_dept is not None:
            map_seq += 1
            dm1 = ShcDepartmentMapping(
                mapping_code=f"SHC-DEPTMAP-{map_seq:03d}",
                problem_id=problem.id,
                department_id=primary_dept.id,
                is_primary=True,
                recommendation_rank=1,
                applies_to_concern_level="all",
                rationale=p_spec["dept_rationale"],
                data_source=marker,
            )
            session.add(dm1)
            mappings_for_prob.append(dm1)

        sec_name = p_spec.get("secondary_department")
        if sec_name:
            sec_dept = _resolve_hospital_department(session, sec_name)
            if sec_dept is not None and (primary_dept is None or sec_dept.id != primary_dept.id):
                map_seq += 1
                is_emerg = "emergency" in sec_dept.name.lower()
                dm2 = ShcDepartmentMapping(
                    mapping_code=f"SHC-DEPTMAP-{map_seq:03d}",
                    problem_id=problem.id,
                    department_id=sec_dept.id,
                    is_primary=False,
                    recommendation_rank=2,
                    applies_to_concern_level="red_flag_escalation" if is_emerg else "moderate_and_higher",
                    rationale=(
                        "Emergency evaluation if safety red flags are present."
                        if is_emerg
                        else f"Secondary specialty support for {p_spec['name']}."
                    ),
                    data_source=marker,
                )
                session.add(dm2)
                mappings_for_prob.append(dm2)
        session.flush()
        dept_map_by_prob_id[problem.id] = mappings_for_prob

    # 3. Mock Patient Profiles & Reproducible Assessments
    existing_opd_patients = list(
        session.execute(select(Patient).order_by(Patient.id.asc()).limit(num_patients))
        .scalars()
        .all()
    )

    # Guarantee coverage across all 18 problems and all 4 outcome scenarios
    scenario_cycle = [
        "lower",
        "moderate",
        "higher",
        "red_flag_low_score",  # explicitly proves red flag is not neutralized by low numerical score
        "lower",
        "moderate",
        "higher",
        "red_flag_high_score",
        "lower",
        "moderate",
    ]

    created_profiles = 0
    created_assessments = 0
    created_responses = 0

    for idx in range(num_patients):
        persona = MOCK_PATIENT_PERSONAS[idx % len(MOCK_PATIENT_PERSONAS)]
        seq = idx + 1
        linked_pat = existing_opd_patients[idx] if idx < len(existing_opd_patients) and idx % 2 == 0 else None

        # Assign problem respecting sex applicability (Women's Health -> female personas)
        candidate_problem = problems[idx % len(problems)]
        if candidate_problem.applicable_sex == "female" and persona["sex"] != "Female":
            female_probs = [p for p in problems if p.applicable_sex == "female"]
            general_probs = [p for p in problems if p.applicable_sex == "all"]
            candidate_problem = general_probs[idx % len(general_probs)] if general_probs else female_probs[0]

        profile = ShcPatientProfile(
            profile_code=f"SHC-PAT-{seq:03d}",
            patient_id=linked_pat.id if linked_pat else None,
            mock_full_name=f"{persona['name']} (Mock)" if idx < len(MOCK_PATIENT_PERSONAS) else f"{persona['name']} #{seq} (Mock)",
            age=persona["age"],
            sex=persona["sex"],
            height_cm=Decimal(str(persona["height"])),
            weight_kg=Decimal(str(persona["weight"])),
            existing_medical_conditions=persona["cond"],
            relevant_family_history=persona["fam"],
            lifestyle_info=persona["life"],
            current_medications=persona["meds"],
            is_mock=True,
            mock_disclaimer="[MOCK DATA - DEMO ONLY] Fictional patient profile.",
            data_source=marker,
        )
        session.add(profile)
        session.flush()
        created_profiles += 1

        scenario = scenario_cycle[idx % len(scenario_cycle)]
        skip_optional = (idx % 3 == 1)
        use_inapplicable = (idx % 4 == 2)

        qnr = qnr_by_prob_id[candidate_problem.id]
        sc = scoring_by_prob_id[candidate_problem.id]
        q_list = questions_by_prob_id[candidate_problem.id]
        answers_map = _pick_mock_answers(
            rng=rng,
            scenario=scenario,
            questions=q_list,
            options_by_q_id=options_by_q_id,
            red_flags_by_q_id=red_flags_by_q_id,
            skip_optional=skip_optional,
            use_inapplicable=use_inapplicable,
        )

        eval_result = evaluate_assessment(
            questions=q_list,
            options_by_question_id=options_by_q_id,
            red_flags_by_question_id=red_flags_by_q_id,
            answers_by_question_code=answers_map,
            result_categories=json.loads(sc.result_categories_json),
        )

        mappings = dept_map_by_prob_id.get(candidate_problem.id, [])
        rec_dept_id: Optional[int] = None
        if eval_result.has_red_flag:
            emerg_map = next(
                (m for m in mappings if m.applies_to_concern_level == "red_flag_escalation"),
                None,
            )
            rec_dept_id = emerg_map.department_id if emerg_map else (mappings[0].department_id if mappings else None)
        else:
            primary_map = next((m for m in mappings if m.is_primary), None)
            rec_dept_id = primary_map.department_id if primary_map else (mappings[0].department_id if mappings else None)

        assessed_at = now_utc - timedelta(days=rng.randint(0, 14), hours=rng.randint(0, 12))
        asm = ShcAssessment(
            assessment_code=f"SHC-ASM-{seq:04d}",
            profile_id=profile.id,
            patient_id=profile.patient_id,
            problem_id=candidate_problem.id,
            questionnaire_id=qnr.id,
            questionnaire_version=qnr.version,
            scoring_config_id=sc.id,
            weighted_score=eval_result.weighted_score,
            answered_max_weighted_score=eval_result.answered_max_weighted_score,
            normalized_score=eval_result.normalized_score,
            answered_scored_count=eval_result.answered_scored_count,
            missing_response_count=eval_result.missing_response_count,
            inapplicable_response_count=eval_result.inapplicable_response_count,
            missing_question_codes_json=json.dumps(eval_result.missing_question_codes),
            triggered_red_flags_json=json.dumps(eval_result.triggered_red_flags),
            has_red_flag=eval_result.has_red_flag,
            stopped_early_for_safety=eval_result.stopped_early_for_safety,
            assessment_category=eval_result.assessment_category,
            recommended_department_id=rec_dept_id,
            reported_symptoms_summary=eval_result.reported_symptoms_summary,
            suggested_next_steps=eval_result.suggested_next_steps,
            score_disclaimer="DEMO_ONLY screening indicator (not a medical diagnosis or disease probability).",
            data_source=marker,
            assessed_at=assessed_at,
        )
        session.add(asm)
        session.flush()
        created_assessments += 1

        for r_idx, ev in enumerate(eval_result.evaluated_responses, start=1):
            resp = ShcQuestionResponse(
                response_code=f"SHC-RSP-{seq:04d}-{r_idx:02d}",
                assessment_id=asm.id,
                question_id=ev.question_id,
                answer_status=ev.answer_status,
                raw_answer_json=(
                    json.dumps(ev.raw_answer) if ev.raw_answer is not None else None
                ),
                display_answer=ev.display_answer,
                raw_score=ev.raw_score,
                question_weight=ev.question_weight,
                weighted_score=ev.weighted_score,
                triggered_red_flag_code=ev.triggered_red_flag_code,
                data_source=marker,
                responded_at=assessed_at + timedelta(seconds=r_idx * 15),
            )
            session.add(resp)
            created_responses += 1

    session.flush()
    return {
        "categories": len(categories_by_name),
        "problems": len(problems),
        "questionnaires": len(qnr_by_prob_id),
        "questions": sum(len(v) for v in questions_by_prob_id.values()),
        "profiles": created_profiles,
        "assessments": created_assessments,
        "responses": created_responses,
    }


def run_self_checkup_generation(
    config: GeneratorConfig,
    seed: int = 42,
    num_patients: int = 28,
    marker: str = SHC_DATA_SOURCE,
    refresh: bool = False,
) -> dict[str, Any]:
    """Ensure schema, idempotently generate self-checkup mock data, and validate."""
    engine = get_hospital_engine(
        config.connection,
        database=config.database,
        allow_production_db=config.allow_production_db,
    )
    test_connection(engine)
    init_schema(engine)

    with session_scope(engine) as session:
        existing = count_self_checkup_records(session, marker)
        existing_total = sum(existing.values())
        if existing_total > 0 and not refresh:
            logger.warning(
                "Found %d existing self-checkup rows for data_source=%r. Skipping insert (pass --refresh to regenerate).",
                existing_total,
                marker,
            )
            inserted_summary = None
        else:
            if existing_total > 0 and refresh:
                logger.info("Resetting existing self-checkup mock data (--refresh)...")
                cleanup_self_checkup_data(session, marker=marker, dry_run=False)
                session.flush()
            inserted_summary = populate_self_checkup_data(
                session,
                seed=seed,
                num_patients=num_patients,
                marker=marker,
            )
            logger.info("Generated self-checkup data: %s", inserted_summary)

        report = validate_self_checkup_data(session, marker=marker)

    return {"inserted": inserted_summary, "validation_report": report}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate DEMO_ONLY mock data for Nepal Mediciti AI Self Health Checkup."
    )
    parser.add_argument("--connection", help="Laravel-style DB connection (pgsql, mysql, sqlite, sqlsrv).")
    parser.add_argument("--database", help="Override target database name.")
    parser.add_argument("--seed", type=int, default=42, help="Deterministic random seed (default: 42).")
    parser.add_argument("--patients", type=int, default=28, help="Number of mock patients/assessments (min 20, default: 28).")
    parser.add_argument("--marker", default=SHC_DATA_SOURCE, help="data_source isolation marker.")
    parser.add_argument("--refresh", action="store_true", help="Reset self-checkup mock data and regenerate.")
    parser.add_argument("--cleanup", action="store_true", help="Delete only self-checkup mock data and exit.")
    parser.add_argument("--validate-only", action="store_true", help="Run validation checks only.")
    parser.add_argument("--yes", action="store_true", help="Skip confirmation prompt on --cleanup.")
    parser.add_argument("--allow-prod-name", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    if args.patients < 20 and not (args.cleanup or args.validate_only):
        parser.error("--patients must be at least 20.")

    cfg = GeneratorConfig.from_env(
        connection=args.connection,
        database=args.database,
        allow_production_db=args.allow_prod_name or None,
    )

    try:
        if args.cleanup:
            engine = get_hospital_engine(
                cfg.connection,
                database=cfg.database,
                allow_production_db=cfg.allow_production_db,
            )
            test_connection(engine)
            init_schema(engine)
            with session_scope(engine) as session:
                counts = count_self_checkup_records(session, args.marker)
                total = sum(counts.values())
                if total == 0:
                    print("No self-checkup mock records found.")
                    return 0
                if not args.yes:
                    reply = input(f"Delete {total} self-checkup mock records? [y/N]: ").strip()
                    if reply.lower() not in ("y", "yes"):
                        print("Aborted.")
                        return 1
                cleanup_self_checkup_data(session, marker=args.marker, dry_run=False)
                print(f"Deleted {total} self-checkup mock records.")
            return 0

        if args.validate_only:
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

        result = run_self_checkup_generation(
            config=cfg,
            seed=args.seed,
            num_patients=args.patients,
            marker=args.marker,
            refresh=args.refresh,
        )
        report = result["validation_report"]
        print_shc_validation_report(report)
        if args.verbose:
            print("\nOutcome distribution:", json.dumps(report.outcome_distribution, indent=2))
        return 0 if report.passed else 1
    except Exception as exc:
        logger.error("Self-checkup generation failed: %s", exc, exc_info=args.verbose)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
