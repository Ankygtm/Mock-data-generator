"""Normalized SQLAlchemy 2.0 models for Nepal Mediciti AI Self Health Checkup (DEMO_ONLY)."""

from __future__ import annotations

from typing import Tuple, Type

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from hospital_data.models import Base, utc_now_naive

SHC_DATA_SOURCE = "DEMO_SELF_HEALTH_CHECKUP"


class ShcProblemCategory(Base):
    __tablename__ = "shc_problem_categories"
    __table_args__ = {
        "comment": "High-level health problem categories for the AI Self Health Checkup demo.",
    }

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    category_code = Column(
        String(32),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique category code (e.g., SHC-CAT-01).",
    )
    name = Column(
        String(100),
        unique=True,
        nullable=False,
        index=True,
        comment="Display name of the health problem category.",
    )
    description = Column(Text, nullable=False, comment="Patient-friendly category summary.")
    display_order = Column(Integer, nullable=False, default=1, comment="UI sort order.")
    is_active = Column(Boolean, nullable=False, default=True, comment="Active flag.")
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        default=SHC_DATA_SOURCE,
        comment="Isolation marker for safe demo-only cleanup.",
    )
    created_at = Column(
        DateTime, nullable=False, default=utc_now_naive, comment="UTC creation timestamp."
    )

    problems = relationship("ShcHealthProblem", back_populates="category")


class ShcHealthProblem(Base):
    __tablename__ = "shc_health_problems"
    __table_args__ = {
        "comment": "Specific patient-reported health problems under each self-checkup category.",
    }

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    problem_code = Column(
        String(32),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique health problem code (e.g., SHC-PROB-01).",
    )
    category_id = Column(
        Integer,
        ForeignKey("shc_problem_categories.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing shc_problem_categories.id.",
    )
    name = Column(
        String(120),
        unique=True,
        nullable=False,
        index=True,
        comment="Patient-facing problem title (e.g., Chest Discomfort, Migraine & Headache).",
    )
    description = Column(
        Text, nullable=False, comment="Plain-language explanation of the health problem."
    )
    trigger_keywords_json = Column(
        Text,
        nullable=False,
        comment="JSON list of patient symptom phrases that route to this problem.",
    )
    applicable_sex = Column(
        String(16),
        nullable=False,
        default="all",
        comment="Target sex applicability (all | female | male).",
    )
    is_active = Column(Boolean, nullable=False, default=True, comment="Active flag.")
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        default=SHC_DATA_SOURCE,
        comment="Isolation marker for safe demo-only cleanup.",
    )
    created_at = Column(
        DateTime, nullable=False, default=utc_now_naive, comment="UTC creation timestamp."
    )

    category = relationship("ShcProblemCategory", back_populates="problems")
    questionnaire = relationship(
        "ShcQuestionnaire", back_populates="problem", uselist=False
    )
    department_mappings = relationship("ShcDepartmentMapping", back_populates="problem")


class ShcQuestionnaire(Base):
    __tablename__ = "shc_questionnaires"
    __table_args__ = {
        "comment": "Problem-specific self-checkup questionnaires (DEMO_ONLY, pending clinical approval).",
    }

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    questionnaire_code = Column(
        String(32),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique questionnaire identifier (e.g., SHC-QNR-01).",
    )
    problem_id = Column(
        Integer,
        ForeignKey("shc_health_problems.id"),
        unique=True,
        nullable=False,
        index=True,
        comment="1-to-1 foreign key referencing shc_health_problems.id.",
    )
    category_id = Column(
        Integer,
        ForeignKey("shc_problem_categories.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing shc_problem_categories.id.",
    )
    name = Column(String(150), nullable=False, comment="Questionnaire display title.")
    description = Column(Text, nullable=False, comment="Overview of questionnaire scope.")
    patient_instructions = Column(
        Text, nullable=False, comment="Clear instructions shown to the patient before starting."
    )
    estimated_minutes = Column(
        Integer, nullable=False, comment="Estimated completion duration in minutes."
    )
    min_age = Column(
        Integer, nullable=True, comment="Minimum applicable patient age in years (nullable)."
    )
    max_age = Column(
        Integer, nullable=True, comment="Maximum applicable patient age in years (nullable)."
    )
    is_active = Column(Boolean, nullable=False, default=True, comment="Active status.")
    version = Column(
        String(20), nullable=False, default="1.0.0-demo", comment="Questionnaire version."
    )
    clinical_approval_status = Column(
        String(64),
        nullable=False,
        default="DEMO_ONLY_PENDING_CLINICAL_APPROVAL",
        comment="Explicit marker that questionnaire weights/rules require Mediciti clinical approval.",
    )
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        default=SHC_DATA_SOURCE,
        comment="Isolation marker for safe demo-only cleanup.",
    )
    created_at = Column(
        DateTime, nullable=False, default=utc_now_naive, comment="UTC creation timestamp."
    )

    problem = relationship("ShcHealthProblem", back_populates="questionnaire")
    questions = relationship("ShcQuestion", back_populates="questionnaire")
    scoring_config = relationship(
        "ShcScoringConfig", back_populates="questionnaire", uselist=False
    )


class ShcQuestion(Base):
    __tablename__ = "shc_questions"
    __table_args__ = {
        "comment": "Weighted and unscored questions belonging to self-checkup questionnaires (DEMO_ONLY).",
    }

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    question_code = Column(
        String(40),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique question identifier (e.g., SHC-Q-01-01).",
    )
    questionnaire_id = Column(
        Integer,
        ForeignKey("shc_questionnaires.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing shc_questionnaires.id.",
    )
    sequence_order = Column(
        Integer, nullable=False, comment="Display sequence order within questionnaire."
    )
    question_text = Column(Text, nullable=False, comment="Plain-language question prompt.")
    question_type = Column(
        String(30),
        nullable=False,
        comment="Input type (single_choice | multiple_choice | yes_no | numeric_input | rating_scale | duration_selection).",
    )
    question_domain = Column(
        String(40),
        nullable=False,
        comment="Clinical/intake domain (demographic | safety_red_flag | duration | frequency | severity | progression | associated_symptoms | numeric_measure | medical_history | lifestyle | family_history).",
    )
    is_scored = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="False for demographic and red-flag safety questions.",
    )
    question_weight = Column(
        Numeric(6, 2),
        nullable=False,
        default=0,
        comment="DEMO_ONLY question weight (0.00 when is_scored=False).",
    )
    scoring_method = Column(
        String(30),
        nullable=False,
        comment="Scoring formula (unscored | option_score | sum_capped | numeric_band | linear_scale).",
    )
    max_raw_score = Column(
        Numeric(8, 2),
        nullable=False,
        default=0,
        comment="Maximum achievable raw answer score for this question.",
    )
    max_weighted_score = Column(
        Numeric(8, 2),
        nullable=False,
        default=0,
        comment="Maximum achievable weighted contribution (max_raw_score * question_weight).",
    )
    clinical_relevance = Column(
        Text, nullable=False, comment="Explanation of why this question is asked."
    )
    is_required = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="Whether the patient must answer (optional questions support missing/inapplicable).",
    )
    allow_inapplicable = Column(
        Boolean,
        nullable=False,
        default=False,
        comment="Whether the patient can select 'Not applicable / Unsure' without zero-risk bias.",
    )
    numeric_unit = Column(
        String(32), nullable=True, comment="Unit label for numeric_input questions (e.g., °F, days)."
    )
    numeric_min = Column(
        Numeric(8, 2), nullable=True, comment="Minimum accepted numeric_input value."
    )
    numeric_max = Column(
        Numeric(8, 2), nullable=True, comment="Maximum accepted numeric_input value."
    )
    weight_label = Column(
        String(64),
        nullable=False,
        default="DEMO_ONLY",
        comment="Explicit label indicating weights are DEMO_ONLY and require clinical approval.",
    )
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        default=SHC_DATA_SOURCE,
        comment="Isolation marker for safe demo-only cleanup.",
    )

    questionnaire = relationship("ShcQuestionnaire", back_populates="questions")
    options = relationship("ShcAnswerOption", back_populates="question")
    red_flag_rules = relationship("ShcRedFlagRule", back_populates="question")


class ShcAnswerOption(Base):
    __tablename__ = "shc_answer_options"
    __table_args__ = {
        "comment": "Answer choices and numeric scoring bands with individual DEMO_ONLY answer scores.",
    }

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    option_code = Column(
        String(48),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique option code (e.g., SHC-OPT-01-01-A).",
    )
    question_id = Column(
        Integer,
        ForeignKey("shc_questions.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing shc_questions.id.",
    )
    option_order = Column(Integer, nullable=False, comment="Display order within question.")
    option_label = Column(String(200), nullable=False, comment="Patient-facing answer label.")
    option_value = Column(String(80), nullable=False, comment="Canonical answer value token.")
    answer_score = Column(
        Numeric(8, 2),
        nullable=True,
        comment="Individual DEMO_ONLY raw score (NULL when inapplicable or unscored).",
    )
    range_min = Column(
        Numeric(8, 2), nullable=True, comment="Inclusive lower bound for numeric_band scoring."
    )
    range_max = Column(
        Numeric(8, 2), nullable=True, comment="Inclusive upper bound for numeric_band scoring."
    )
    is_inapplicable_choice = Column(
        Boolean,
        nullable=False,
        default=False,
        comment="True when selecting this option marks the question inapplicable rather than 0-risk.",
    )
    score_label = Column(
        String(32),
        nullable=False,
        default="DEMO_ONLY",
        comment="Explicit label marking option scores as DEMO_ONLY.",
    )
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        default=SHC_DATA_SOURCE,
        comment="Isolation marker for safe demo-only cleanup.",
    )

    question = relationship("ShcQuestion", back_populates="options")


class ShcRedFlagRule(Base):
    __tablename__ = "shc_red_flag_rules"
    __table_args__ = {
        "comment": "Independent safety and red-flag escalation rules (never neutralized by low scores).",
    }

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    rule_code = Column(
        String(40),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique red-flag rule identifier (e.g., SHC-RF-001).",
    )
    problem_id = Column(
        Integer,
        ForeignKey("shc_health_problems.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing shc_health_problems.id.",
    )
    question_id = Column(
        Integer,
        ForeignKey("shc_questions.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing the safety screening question in shc_questions.id.",
    )
    trigger_operator = Column(
        String(20),
        nullable=False,
        default="equals",
        comment="Matching operator (equals | contains_any | gte).",
    )
    trigger_answer_value = Column(
        String(120),
        nullable=False,
        comment="Answer value or comma-separated tokens that trigger this red flag.",
    )
    safety_category = Column(
        String(80),
        nullable=False,
        comment="Safety domain (e.g., Cardiac Emergency, Neurologic Emergency, Airway/Breathing, Mental Health Crisis).",
    )
    escalation_priority = Column(
        String(30),
        nullable=False,
        comment="Escalation urgency (CRITICAL_IMMEDIATE | URGENT_SAME_DAY).",
    )
    patient_guidance = Column(
        Text,
        nullable=False,
        comment="Non-diagnostic urgent-care / emergency guidance (includes Nepal Mediciti 1134 hotline).",
    )
    stop_questionnaire = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="True when the questionnaire should halt immediately upon triggering this rule.",
    )
    rule_label = Column(
        String(64),
        nullable=False,
        default="DEMO_ONLY",
        comment="Explicit label indicating red-flag configuration requires Mediciti clinical sign-off.",
    )
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        default=SHC_DATA_SOURCE,
        comment="Isolation marker for safe demo-only cleanup.",
    )

    question = relationship("ShcQuestion", back_populates="red_flag_rules")


class ShcScoringConfig(Base):
    __tablename__ = "shc_scoring_configs"
    __table_args__ = {
        "comment": "Per-problem weighted scoring configuration and DEMO_ONLY result category thresholds.",
    }

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    config_code = Column(
        String(40),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique scoring config code (e.g., SHC-SC-01).",
    )
    problem_id = Column(
        Integer,
        ForeignKey("shc_health_problems.id"),
        unique=True,
        nullable=False,
        index=True,
        comment="Foreign key referencing shc_health_problems.id.",
    )
    questionnaire_id = Column(
        Integer,
        ForeignKey("shc_questionnaires.id"),
        unique=True,
        nullable=False,
        index=True,
        comment="Foreign key referencing shc_questionnaires.id.",
    )
    scoring_algorithm = Column(
        String(120),
        nullable=False,
        default="WEIGHTED_SUM_EXCLUDING_MISSING_NORMALIZED_0_100",
        comment="Formula identifier: Sum(answer_score * question_weight) over answered applicable questions.",
    )
    question_weights_json = Column(
        Text,
        nullable=False,
        comment="JSON map of question_code -> DEMO_ONLY weight and max_weighted_score.",
    )
    min_possible_score = Column(
        Numeric(8, 2),
        nullable=False,
        default=0,
        comment="Minimum possible weighted score (0.00).",
    )
    max_possible_score = Column(
        Numeric(8, 2),
        nullable=False,
        comment="Maximum possible weighted score when all scored questions are answered.",
    )
    normalization_method = Column(
        String(150),
        nullable=False,
        default="(weighted_score / answered_max_weighted_score) * 100",
        comment="0-100 normalization formula that excludes missing/inapplicable questions.",
    )
    result_categories_json = Column(
        Text,
        nullable=False,
        comment="JSON list of DEMO_ONLY screening bands (Lower/Moderate/Higher concern) with explanations & next steps.",
    )
    config_label = Column(
        String(64),
        nullable=False,
        default="DEMO_ONLY_REQUIRES_MEDICITI_CLINICAL_APPROVAL",
        comment="Mandatory DEMO_ONLY disclaimer tag.",
    )
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        default=SHC_DATA_SOURCE,
        comment="Isolation marker for safe demo-only cleanup.",
    )

    questionnaire = relationship("ShcQuestionnaire", back_populates="scoring_config")


class ShcDepartmentMapping(Base):
    __tablename__ = "shc_department_mappings"
    __table_args__ = (
        UniqueConstraint(
            "problem_id",
            "department_id",
            "data_source",
            name="uq_shc_problem_department",
        ),
        {
            "comment": "Configurable mapping between self-checkup health problems and real hospital departments.",
        },
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    mapping_code = Column(
        String(40),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique mapping code (e.g., SHC-DEPTMAP-001).",
    )
    problem_id = Column(
        Integer,
        ForeignKey("shc_health_problems.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing shc_health_problems.id.",
    )
    department_id = Column(
        Integer,
        ForeignKey("departments.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing existing hospital departments.id.",
    )
    is_primary = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="True for the primary recommended specialty department.",
    )
    recommendation_rank = Column(
        Integer,
        nullable=False,
        default=1,
        comment="Ordering rank (1 = top recommendation).",
    )
    applies_to_concern_level = Column(
        String(40),
        nullable=False,
        default="all",
        comment="Concern level filter (all | moderate_and_higher | red_flag_escalation).",
    )
    rationale = Column(
        String(255),
        nullable=False,
        comment="Non-diagnostic routing rationale for recommending this department.",
    )
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        default=SHC_DATA_SOURCE,
        comment="Isolation marker for safe demo-only cleanup.",
    )

    problem = relationship("ShcHealthProblem", back_populates="department_mappings")


class ShcPatientProfile(Base):
    __tablename__ = "shc_patient_profiles"
    __table_args__ = {
        "comment": "Fictional patient profiles for AI Self Health Checkup demos (explicitly marked mock data).",
    }

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    profile_code = Column(
        String(32),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique mock profile code (e.g., SHC-PAT-001).",
    )
    patient_id = Column(
        Integer,
        ForeignKey("patients.id"),
        nullable=True,
        index=True,
        comment="Optional foreign key linking to existing hospital patients.id.",
    )
    mock_full_name = Column(
        String(120), nullable=False, comment="Fictional patient name (non-real demo persona)."
    )
    age = Column(Integer, nullable=False, comment="Age in years.")
    sex = Column(String(16), nullable=False, comment="Biological sex (Male | Female | Other).")
    height_cm = Column(Numeric(5, 1), nullable=False, comment="Height in centimeters (cm).")
    weight_kg = Column(Numeric(5, 1), nullable=False, comment="Weight in kilograms (kg).")
    existing_medical_conditions = Column(
        Text, nullable=False, comment="Comma-separated synthetic pre-existing conditions."
    )
    relevant_family_history = Column(
        Text, nullable=False, comment="Fictional family medical history summary."
    )
    lifestyle_info = Column(
        Text, nullable=False, comment="Synthetic lifestyle summary (smoking, sleep, activity, diet)."
    )
    current_medications = Column(
        Text, nullable=False, comment="Fictional current medications or 'None'."
    )
    is_mock = Column(
        Boolean, nullable=False, default=True, comment="Explicit flag marking mock patient data."
    )
    mock_disclaimer = Column(
        String(255),
        nullable=False,
        default="[MOCK DATA - DEMO ONLY] Fictional patient profile.",
        comment="Mock data notice.",
    )
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        default=SHC_DATA_SOURCE,
        comment="Isolation marker for safe demo-only cleanup.",
    )
    created_at = Column(
        DateTime, nullable=False, default=utc_now_naive, comment="UTC creation timestamp."
    )


class ShcAssessment(Base):
    __tablename__ = "shc_assessments"
    __table_args__ = {
        "comment": "Reproducible AI Self Health Checkup assessment results computed from responses & scoring config.",
    }

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    assessment_code = Column(
        String(40),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique assessment code (e.g., SHC-ASM-0001).",
    )
    profile_id = Column(
        Integer,
        ForeignKey("shc_patient_profiles.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing shc_patient_profiles.id.",
    )
    patient_id = Column(
        Integer,
        ForeignKey("patients.id"),
        nullable=True,
        index=True,
        comment="Optional foreign key referencing patients.id.",
    )
    problem_id = Column(
        Integer,
        ForeignKey("shc_health_problems.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing shc_health_problems.id.",
    )
    questionnaire_id = Column(
        Integer,
        ForeignKey("shc_questionnaires.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing shc_questionnaires.id.",
    )
    questionnaire_version = Column(
        String(20), nullable=False, comment="Version of questionnaire used at assessment time."
    )
    scoring_config_id = Column(
        Integer,
        ForeignKey("shc_scoring_configs.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing shc_scoring_configs.id.",
    )
    weighted_score = Column(
        Numeric(8, 2),
        nullable=False,
        default=0,
        comment="Sum of (answer_score * question_weight) across answered, applicable scored questions.",
    )
    answered_max_weighted_score = Column(
        Numeric(8, 2),
        nullable=False,
        default=0,
        comment="Denominator max weighted score excluding missing/inapplicable/stopped questions.",
    )
    normalized_score = Column(
        Numeric(6, 2),
        nullable=True,
        comment="Normalized 0-100 screening indicator (NULL if no scored questions were answered).",
    )
    answered_scored_count = Column(
        Integer, nullable=False, default=0, comment="Count of answered applicable scored questions."
    )
    missing_response_count = Column(
        Integer, nullable=False, default=0, comment="Count of skipped/missing questions."
    )
    inapplicable_response_count = Column(
        Integer, nullable=False, default=0, comment="Count of inapplicable questions."
    )
    missing_question_codes_json = Column(
        Text,
        nullable=False,
        default="[]",
        comment="JSON list of question codes that were missing or inapplicable.",
    )
    triggered_red_flags_json = Column(
        Text,
        nullable=False,
        default="[]",
        comment="JSON list of triggered safety red-flag rule details.",
    )
    has_red_flag = Column(
        Boolean,
        nullable=False,
        default=False,
        index=True,
        comment="True when one or more safety red-flag rules triggered (overrides low score).",
    )
    stopped_early_for_safety = Column(
        Boolean,
        nullable=False,
        default=False,
        comment="True if questionnaire stopped immediately upon a red-flag trigger.",
    )
    assessment_category = Column(
        String(60),
        nullable=False,
        index=True,
        comment="Screening band (Lower concern | Moderate concern | Higher concern | Urgent safety escalation).",
    )
    recommended_department_id = Column(
        Integer,
        ForeignKey("departments.id"),
        nullable=True,
        index=True,
        comment="Recommended hospital department FK referencing departments.id.",
    )
    reported_symptoms_summary = Column(
        Text, nullable=False, comment="Summary of patient's reported answers and symptoms."
    )
    suggested_next_steps = Column(
        Text, nullable=False, comment="Non-diagnostic patient-facing next steps."
    )
    score_disclaimer = Column(
        String(255),
        nullable=False,
        default="DEMO_ONLY screening indicator (not a medical diagnosis or disease probability).",
        comment="Explicit non-diagnostic DEMO_ONLY disclaimer.",
    )
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        default=SHC_DATA_SOURCE,
        comment="Isolation marker for safe demo-only cleanup.",
    )
    assessed_at = Column(
        DateTime, nullable=False, default=utc_now_naive, comment="Assessment creation timestamp."
    )

    responses = relationship("ShcQuestionResponse", back_populates="assessment")


class ShcQuestionResponse(Base):
    __tablename__ = "shc_question_responses"
    __table_args__ = (
        UniqueConstraint(
            "assessment_id",
            "question_id",
            name="uq_shc_assessment_question",
        ),
        {
            "comment": "Individual question answers and score breakdowns belonging to shc_assessments.",
        },
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    response_code = Column(
        String(48),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique response code (e.g., SHC-RSP-0001-01).",
    )
    assessment_id = Column(
        Integer,
        ForeignKey("shc_assessments.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing shc_assessments.id.",
    )
    question_id = Column(
        Integer,
        ForeignKey("shc_questions.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing shc_questions.id.",
    )
    answer_status = Column(
        String(30),
        nullable=False,
        comment="Response state (answered | missing | inapplicable | not_reached_stopped).",
    )
    raw_answer_json = Column(
        Text,
        nullable=True,
        comment="JSON-encoded raw patient response (string, number, boolean, or list; NULL if missing).",
    )
    display_answer = Column(
        Text, nullable=False, comment="Human-readable summary of the answer or skip state."
    )
    raw_score = Column(
        Numeric(8, 2),
        nullable=True,
        comment="Individual answer score (NULL for unscored, missing, or inapplicable questions).",
    )
    question_weight = Column(
        Numeric(6, 2),
        nullable=False,
        default=0,
        comment="Question weight snapshot applied at evaluation time.",
    )
    weighted_score = Column(
        Numeric(8, 2),
        nullable=True,
        comment="Computed raw_score * question_weight (NULL if missing/inapplicable/unscored).",
    )
    triggered_red_flag_code = Column(
        String(40),
        nullable=True,
        comment="Red-flag rule code triggered by this answer, if any.",
    )
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        default=SHC_DATA_SOURCE,
        comment="Isolation marker for safe demo-only cleanup.",
    )
    responded_at = Column(
        DateTime, nullable=False, default=utc_now_naive, comment="Response timestamp."
    )

    assessment = relationship("ShcAssessment", back_populates="responses")


# Child-to-parent deletion order for safe demo-only reset
SHC_DELETE_ORDER: Tuple[Type[Base], ...] = (
    ShcQuestionResponse,
    ShcAssessment,
    ShcPatientProfile,
    ShcDepartmentMapping,
    ShcScoringConfig,
    ShcRedFlagRule,
    ShcAnswerOption,
    ShcQuestion,
    ShcQuestionnaire,
    ShcHealthProblem,
    ShcProblemCategory,
)

# Parent-to-child order of all self-checkup models
SHC_MODEL_ORDER: Tuple[Type[Base], ...] = (
    ShcProblemCategory,
    ShcHealthProblem,
    ShcQuestionnaire,
    ShcQuestion,
    ShcAnswerOption,
    ShcRedFlagRule,
    ShcScoringConfig,
    ShcDepartmentMapping,
    ShcPatientProfile,
    ShcAssessment,
    ShcQuestionResponse,
)
