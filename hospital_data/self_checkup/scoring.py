"""Deterministic DEMO_ONLY scoring and red-flag evaluation engine for AI Self Health Checkup."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Optional, Sequence


DEFAULT_RESULT_CATEGORIES: list[dict[str, Any]] = [
    {
        "category": "Lower concern",
        "min_normalized": 0.0,
        "max_normalized": 33.99,
        "explanation": (
            "DEMO_ONLY screening indicator: Reported symptoms currently fall in the lower concern "
            "questionnaire band. This is not a medical diagnosis or disease probability."
        ),
        "next_steps": (
            "Monitor symptoms, maintain healthy hydration and rest, and book a routine OPD "
            "consultation if symptoms persist or worsen."
        ),
    },
    {
        "category": "Moderate concern",
        "min_normalized": 34.0,
        "max_normalized": 66.99,
        "explanation": (
            "DEMO_ONLY screening indicator: Symptom duration, frequency, or severity falls in the "
            "moderate concern questionnaire band. This is not a medical diagnosis."
        ),
        "next_steps": (
            "Schedule an outpatient consultation with the recommended Nepal Mediciti specialty "
            "department within the next 1–3 days for clinical evaluation."
        ),
    },
    {
        "category": "Higher concern",
        "min_normalized": 67.0,
        "max_normalized": 100.0,
        "explanation": (
            "DEMO_ONLY screening indicator: Multiple high-weight severity, progression, or "
            "associated symptom indicators fall in the higher concern band. Not a diagnosis."
        ),
        "next_steps": (
            "Seek prompt same-day or priority outpatient medical review with the recommended "
            "department, or visit Urgent/Emergency Care (1134) if symptoms worsen."
        ),
    },
]


@dataclass
class EvaluatedResponse:
    question_code: str
    question_id: int
    answer_status: str  # answered | missing | inapplicable | not_reached_stopped
    raw_answer: Any
    display_answer: str
    raw_score: Optional[Decimal]
    question_weight: Decimal
    weighted_score: Optional[Decimal]
    triggered_red_flag_code: Optional[str] = None


@dataclass
class AssessmentEvaluationResult:
    weighted_score: Decimal
    answered_max_weighted_score: Decimal
    normalized_score: Optional[Decimal]
    answered_scored_count: int
    missing_response_count: int
    inapplicable_response_count: int
    missing_question_codes: list[str] = field(default_factory=list)
    triggered_red_flags: list[dict[str, Any]] = field(default_factory=list)
    has_red_flag: bool = False
    stopped_early_for_safety: bool = False
    assessment_category: str = "Lower concern"
    reported_symptoms_summary: str = ""
    suggested_next_steps: str = ""
    evaluated_responses: list[EvaluatedResponse] = field(default_factory=list)


def _normalize_bool_or_token(value: Any) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value).strip().lower()


def _matches_red_flag(rule: Any, raw_answer: Any) -> bool:
    op = str(getattr(rule, "trigger_operator", "equals")).strip().lower()
    target_raw = str(getattr(rule, "trigger_answer_value", "")).strip()

    if op == "equals":
        return _normalize_bool_or_token(raw_answer) == _normalize_bool_or_token(target_raw)

    if op == "contains_any":
        tokens = {t.strip().lower() for t in target_raw.split(",") if t.strip()}
        if isinstance(raw_answer, (list, tuple, set)):
            ans_tokens = {_normalize_bool_or_token(x) for x in raw_answer}
            return bool(tokens & ans_tokens)
        ans_str = _normalize_bool_or_token(raw_answer)
        return any(tok in ans_str for tok in tokens)

    if op == "gte":
        try:
            return float(raw_answer) >= float(target_raw)
        except (TypeError, ValueError):
            return False

    return False


def _to_decimal(val: Any) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def evaluate_assessment(
    questions: Sequence[Any],
    options_by_question_id: dict[int, Sequence[Any]],
    red_flags_by_question_id: dict[int, Sequence[Any]],
    answers_by_question_code: dict[str, dict[str, Any]],
    result_categories: Optional[list[dict[str, Any]]] = None,
) -> AssessmentEvaluationResult:
    """Reproducibly compute red-flag status, weighted score, and normalized 0-100 score.

    Missing and inapplicable responses are excluded from both numerator and denominator
    so they are never treated as zero-risk answers. Triggered safety red flags are never
    neutralized by a low numerical score.
    """
    ordered_questions = sorted(questions, key=lambda q: q.sequence_order)
    categories = result_categories or DEFAULT_RESULT_CATEGORIES

    total_weighted = Decimal("0.00")
    answered_max_weighted = Decimal("0.00")
    answered_scored_count = 0
    missing_count = 0
    inapplicable_count = 0
    missing_codes: list[str] = []
    triggered_flags: list[dict[str, Any]] = []
    evaluated_responses: list[EvaluatedResponse] = []
    summary_parts: list[str] = []
    stopped_early = False

    for q in ordered_questions:
        q_code = q.question_code
        q_weight = _to_decimal(q.question_weight)
        q_opts = sorted(options_by_question_id.get(q.id, []), key=lambda o: o.option_order)
        opt_by_val = {str(o.option_value).strip().lower(): o for o in q_opts}

        if stopped_early:
            evaluated_responses.append(
                EvaluatedResponse(
                    question_code=q_code,
                    question_id=q.id,
                    answer_status="not_reached_stopped",
                    raw_answer=None,
                    display_answer="Not reached (questionnaire stopped early due to safety red flag)",
                    raw_score=None,
                    question_weight=q_weight,
                    weighted_score=None,
                )
            )
            continue

        ans_entry = answers_by_question_code.get(q_code) or {}
        explicit_status = str(ans_entry.get("answer_status") or "").strip().lower()
        raw_answer = ans_entry.get("raw_answer")

        is_missing = (
            explicit_status == "missing"
            or raw_answer is None
            or (isinstance(raw_answer, str) and raw_answer.strip() == "")
            or (isinstance(raw_answer, (list, tuple)) and len(raw_answer) == 0)
        )
        if is_missing and explicit_status != "inapplicable":
            missing_count += 1
            missing_codes.append(q_code)
            evaluated_responses.append(
                EvaluatedResponse(
                    question_code=q_code,
                    question_id=q.id,
                    answer_status="missing",
                    raw_answer=None,
                    display_answer="Skipped / missing response (excluded from score denominator)",
                    raw_score=None,
                    question_weight=q_weight,
                    weighted_score=None,
                )
            )
            continue

        # Check explicit inapplicable status or inapplicable option selection
        inapp_opt = None
        if isinstance(raw_answer, str):
            cand = opt_by_val.get(raw_answer.strip().lower())
            if cand is not None and cand.is_inapplicable_choice:
                inapp_opt = cand
        if explicit_status == "inapplicable" or inapp_opt is not None:
            inapplicable_count += 1
            missing_codes.append(q_code)
            disp = inapp_opt.option_label if inapp_opt else "Not applicable / unsure"
            evaluated_responses.append(
                EvaluatedResponse(
                    question_code=q_code,
                    question_id=q.id,
                    answer_status="inapplicable",
                    raw_answer=raw_answer,
                    display_answer=f"{disp} (excluded from score denominator)",
                    raw_score=None,
                    question_weight=q_weight,
                    weighted_score=None,
                )
            )
            continue

        # Evaluate safety red flags on answered question
        triggered_rule_code: Optional[str] = None
        for rule in red_flags_by_question_id.get(q.id, []):
            if _matches_red_flag(rule, raw_answer):
                triggered_rule_code = rule.rule_code
                triggered_flags.append(
                    {
                        "rule_code": rule.rule_code,
                        "question_code": q_code,
                        "safety_category": rule.safety_category,
                        "escalation_priority": rule.escalation_priority,
                        "patient_guidance": rule.patient_guidance,
                        "stop_questionnaire": bool(rule.stop_questionnaire),
                        "rule_label": rule.rule_label,
                    }
                )
                if rule.stop_questionnaire:
                    stopped_early = True

        # Compute raw score & display text
        raw_score: Optional[Decimal] = None
        weighted_val: Optional[Decimal] = None
        display_answer = str(raw_answer)

        method = str(q.scoring_method).strip().lower()
        if not q.is_scored or method == "unscored":
            if isinstance(raw_answer, bool):
                display_answer = "Yes" if raw_answer else "No"
            elif isinstance(raw_answer, str) and raw_answer.strip().lower() in opt_by_val:
                display_answer = opt_by_val[raw_answer.strip().lower()].option_label
            elif isinstance(raw_answer, (list, tuple)):
                labels = [
                    opt_by_val[str(v).strip().lower()].option_label
                    if str(v).strip().lower() in opt_by_val
                    else str(v)
                    for v in raw_answer
                ]
                display_answer = ", ".join(labels)
        elif method == "option_score":
            key = _normalize_bool_or_token(raw_answer)
            opt = opt_by_val.get(key)
            if opt is not None and opt.answer_score is not None:
                raw_score = _to_decimal(opt.answer_score)
                display_answer = opt.option_label
            else:
                raw_score = Decimal("0.00")
        elif method == "sum_capped":
            selected = raw_answer if isinstance(raw_answer, (list, tuple)) else [raw_answer]
            raw_sum = Decimal("0.00")
            labels = []
            for item in selected:
                opt = opt_by_val.get(_normalize_bool_or_token(item))
                if opt is not None:
                    labels.append(opt.option_label)
                    if opt.answer_score is not None:
                        raw_sum += _to_decimal(opt.answer_score)
                else:
                    labels.append(str(item))
            cap = _to_decimal(q.max_raw_score)
            raw_score = min(raw_sum, cap)
            display_answer = ", ".join(labels)
        elif method == "numeric_band":
            num_val = float(raw_answer)
            unit = f" {q.numeric_unit}" if q.numeric_unit else ""
            display_answer = f"{raw_answer}{unit}".strip()
            matched_score: Optional[Decimal] = None
            for opt in q_opts:
                if opt.is_inapplicable_choice or opt.answer_score is None:
                    continue
                low = float(opt.range_min) if opt.range_min is not None else float("-inf")
                high = float(opt.range_max) if opt.range_max is not None else float("inf")
                if low <= num_val <= high:
                    matched_score = _to_decimal(opt.answer_score)
                    break
            raw_score = matched_score if matched_score is not None else Decimal("0.00")
        elif method == "linear_scale":
            key = str(int(float(raw_answer)))
            opt = opt_by_val.get(key)
            if opt is not None and opt.answer_score is not None:
                raw_score = _to_decimal(opt.answer_score)
                display_answer = opt.option_label
            else:
                clamped = max(Decimal("0.00"), min(_to_decimal(q.max_raw_score), _to_decimal(float(raw_answer) - 1)))
                raw_score = clamped
                display_answer = f"{key} / 5"

        if q.is_scored and raw_score is not None:
            weighted_val = (raw_score * q_weight).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            total_weighted += weighted_val
            answered_max_weighted += _to_decimal(q.max_weighted_score)
            answered_scored_count += 1

        if q.question_domain != "demographic":
            summary_parts.append(f"{q.question_domain}: {display_answer}")

        evaluated_responses.append(
            EvaluatedResponse(
                question_code=q_code,
                question_id=q.id,
                answer_status="answered",
                raw_answer=raw_answer,
                display_answer=display_answer,
                raw_score=raw_score,
                question_weight=q_weight,
                weighted_score=weighted_val,
                triggered_red_flag_code=triggered_rule_code,
            )
        )

    normalized: Optional[Decimal] = None
    if answered_max_weighted > Decimal("0.00"):
        ratio = (total_weighted / answered_max_weighted) * Decimal("100")
        normalized = ratio.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    has_red_flag = len(triggered_flags) > 0
    if has_red_flag:
        assessment_category = "Urgent safety escalation"
        guidance_items = []
        for rf in triggered_flags:
            g = f"[{rf['escalation_priority']} - {rf['safety_category']}] {rf['patient_guidance']}"
            if g not in guidance_items:
                guidance_items.append(g)
        suggested_next_steps = " ".join(guidance_items)
    elif normalized is None:
        assessment_category = "Incomplete screening"
        suggested_next_steps = (
            "Insufficient scored responses were provided to compute a screening indicator. "
            "Please complete the questionnaire or book an OPD consultation for evaluation."
        )
    else:
        norm_float = float(normalized)
        matched_band = categories[0]
        for band in categories:
            if float(band["min_normalized"]) <= norm_float <= float(band["max_normalized"]):
                matched_band = band
                break
        else:
            if norm_float >= float(categories[-1]["min_normalized"]):
                matched_band = categories[-1]
        assessment_category = str(matched_band["category"])
        suggested_next_steps = str(matched_band["next_steps"])

    if (missing_count > 0 or inapplicable_count > 0) and not has_red_flag:
        suggested_next_steps += (
            f" Note: {missing_count} skipped and {inapplicable_count} inapplicable item(s) "
            "were excluded from the scoring denominator rather than treated as zero-risk."
        )

    return AssessmentEvaluationResult(
        weighted_score=total_weighted.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
        answered_max_weighted_score=answered_max_weighted.quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        ),
        normalized_score=normalized,
        answered_scored_count=answered_scored_count,
        missing_response_count=missing_count,
        inapplicable_response_count=inapplicable_count,
        missing_question_codes=missing_codes,
        triggered_red_flags=triggered_flags,
        has_red_flag=has_red_flag,
        stopped_early_for_safety=stopped_early,
        assessment_category=assessment_category,
        reported_symptoms_summary="; ".join(summary_parts[:8]),
        suggested_next_steps=suggested_next_steps,
        evaluated_responses=evaluated_responses,
    )
