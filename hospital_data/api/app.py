"""FastAPI application for the Hospital OPD External Patient Appointment Booking Agent."""

from __future__ import annotations

import calendar
import hmac
import logging
import os
import re
import uuid
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Iterator, Literal, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy import and_, func, or_, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from hospital_data.api.auth import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from hospital_data.api.pdf_confirmation import generate_appointment_confirmation_pdf
from hospital_data.api.schemas import (
    AppointmentCancelRequest,
    AppointmentCancelResponse,
    AppointmentConfirmationResponse,
    AppointmentCreateRequest,
    AppointmentLookupQuery,
    AppointmentLookupResponse,
    AppointmentPreviewRequest,
    AppointmentPreviewResponse,
    AppointmentUpdateRequest,
    AuthLoginRequest,
    AuthRegisterRequest,
    AuthResponse,
    DateRangeOut,
    DepartmentListResponse,
    DepartmentOpdStatsOut,
    DepartmentOut,
    DepartmentSlotsResponse,
    DiagnosisOut,
    DiseaseIntelligenceItemOut,
    DoctorDetailOut,
    DoctorListResponse,
    DoctorScheduleOut,
    DoctorSlotsResponse,
    DoctorSummaryOut,
    DoctorTodayDashboardResponse,
    DoctorTodayPatientOut,
    HealthCheckResponse,
    HealthPackageListResponse,
    HealthPackageOut,
    LabReportLookupRequest,
    LabReportOut,
    LocationAreaStatsOut,
    LocationMunicipalityStatsOut,
    LocationWiseIntelligenceOut,
    MedicalHistoryOut,
    OpdVisitConfirmRequest,
    OpdVisitDetailOut,
    OpdVisitIntelligenceOut,
    OpdVisitListResponse,
    OpdVisitRevenueOut,
    PatientClinicalSummaryResponse,
    PatientCreateRequest,
    PatientIntelligenceResponse,
    PatientLookupRequest,
    PatientLookupResponse,
    PatientOut,
    PatientPrescriptionsResponse,
    PrescriptionIntelligenceOut,
    PrescriptionOut,
    RecommendedDoctorOut,
    RecommendedTestOut,
    RecommendedTestsIntelligenceOut,
    ReturningPatientIntelligenceOut,
    RevenueIntelligenceOut,
    SlotAvailabilitySummary,
    SlotOut,
    TriageRequest,
    TriageResponse,
    UserListResponse,
    UserOut,
    UserType,
)
from hospital_data.config import BASE_DIR, GeneratorConfig, get_hospital_connection_config
from hospital_data.database import get_hospital_engine, get_session_factory, init_schema
from hospital_data.models import (
    Appointment,
    AppointmentSlot,
    Department,
    Diagnosis,
    Doctor,
    DoctorSchedule,
    HealthPackage,
    LabOrder,
    OpdVisit,
    Patient,
    PatientMedicalHistory,
    Prescription,
    SymptomDepartmentMapping,
    UserAccount,
    utc_now_naive,
)
from hospital_data.seed_data import parse_nepal_location

logger = logging.getLogger(__name__)

DEFAULT_CONFIRMATIONS_DIR = BASE_DIR / "output" / "confirmations"
NON_DIAGNOSTIC_DISCLAIMER = (
    "This department and doctor suggestion is for appointment routing only and is not a "
    "medical diagnosis. A qualified physician will evaluate your symptoms during consultation."
)
REQUIRED_PATIENT_REGISTRATION_FIELDS: list[str] = [
    "full_name",
    "date_of_birth",
    "gender",
    "phone_number",
    "address",
]
OPTIONAL_PATIENT_REGISTRATION_FIELDS: list[str] = [
    "email",
    "blood_group",
    "existing_conditions",
    "known_allergies",
    "current_medications",
    "medical_history_notes",
]

_TRIAGE_STOPWORDS: frozenset[str] = frozenset(
    {
        # English generic words
        "pain", "ache", "feeling", "feel", "have", "been", "very", "severe",
        "mild", "chronic", "acute", "persistent", "checkup", "problem", "issue",
        "with", "from", "high", "low", "hard", "bad", "type", "types",
        # Romanized Nepali (post-normalization) generic verbs/pronouns/modifiers
        "dukhxa", "dukhyo", "dukhne", "dukhdai", "hunxa", "hune", "vayo",
        "bhayo", "auxa", "aune", "lagxa", "lagne", "garo", "garda", "garxa",
        "mero", "malai", "dherai", "ekdam", "halka", "ali", "bata", "pani",
        "badhyo", "sunniyo", "polxa", "bhari", "lai",
        # Devanagari generic verbs/pronouns/modifiers
        "दुख्छ", "हुन्छ", "लाग्छ", "आउँछ", "मेरो", "मलाई", "धेरै", "पोल्छ",
    }
)


def _normalize_symptom_text(text: str) -> str:
    """Lowercase and normalize common Romanized Nepali spelling variations."""
    normalized = " ".join(text.lower().split())
    normalized = re.sub(r"ch?ha\b", "xa", normalized)
    normalized = normalized.replace("aau", "au")
    normalized = re.sub(r"aa+", "a", normalized)
    return normalized


def _extract_symptom_tokens(normalized_text: str) -> set[str]:
    """Extract meaningful symptom tokens (>=3 chars) excluding generic stopwords."""
    tokens = re.findall(r"[a-z0-9\u0900-\u097F]+", normalized_text)
    return {tok for tok in tokens if len(tok) >= 3 and tok not in _TRIAGE_STOPWORDS}


def _extract_nepal_phone_core(raw: str) -> str:
    """Normalize phone input to core digits, stripping optional +977/977/00977 or leading 0."""
    digits = re.sub(r"\D+", "", raw or "")
    if digits.startswith("00977") and len(digits) > 12:
        digits = digits[5:]
    elif digits.startswith("977") and len(digits) > 10:
        digits = digits[3:]
    if len(digits) == 11 and digits.startswith("09"):
        digits = digits[1:]
    return digits


def _canonicalize_nepal_phone(raw: str) -> str:
    """Format 10-digit Nepali mobile numbers as +977-XXXXX-XXXXX for storage."""
    core = _extract_nepal_phone_core(raw)
    if len(core) == 10 and core.startswith("9"):
        return f"+977-{core[:5]}-{core[5:]}"
    return raw.strip()


def _nepal_phone_digit_variants(raw: str) -> set[str]:
    """Return stripped-digit representations for duplicate phone detection across formats."""
    core = _extract_nepal_phone_core(raw)
    if not core:
        return set()
    return {core, f"977{core}", f"00977{core}", f"0{core}"}


def _load_cors_origins() -> list[str]:
    raw = os.getenv(
        "API_CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000",
    )
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


def _get_db(request: Request) -> Iterator[Session]:
    factory = request.app.state.session_factory
    session: Session = factory()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _current_hospital_now() -> datetime:
    """Return current naive wall-clock datetime in the hospital's timezone."""
    tz_name = os.getenv("HOSPITAL_TIMEZONE", "Asia/Kathmandu").strip() or "Asia/Kathmandu"
    try:
        return datetime.now(ZoneInfo(tz_name)).replace(tzinfo=None)
    except ZoneInfoNotFoundError:
        return datetime.now()


def _not_past_slot_clause(now_dt: Optional[datetime] = None):
    """SQLAlchemy filter excluding past dates and today's elapsed/current timings."""
    ref = now_dt or _current_hospital_now()
    return or_(
        AppointmentSlot.slot_date > ref.date(),
        and_(
            AppointmentSlot.slot_date == ref.date(),
            AppointmentSlot.start_time > ref.time(),
        ),
    )


def _is_slot_in_past(slot: AppointmentSlot, now_dt: Optional[datetime] = None) -> bool:
    """Return True if the slot's date is before today or its start_time has already passed today."""
    ref = now_dt or _current_hospital_now()
    if slot.slot_date < ref.date():
        return True
    if slot.slot_date == ref.date() and slot.start_time <= ref.time():
        return True
    return False


def _departments_to_out(
    session: Session,
    depts: list[Department],
    ref_date: date,
    target_date: Optional[date] = None,
    now_dt: Optional[datetime] = None,
) -> list[DepartmentOut]:
    """Serialize departments in batch with active doctor and bookable slot counts."""
    if not depts:
        return []
    eff_now = now_dt or _current_hospital_now()
    dept_ids = [d.id for d in depts]
    doc_rows = session.execute(
        select(Doctor.department_id, func.count(Doctor.id))
        .where(Doctor.department_id.in_(dept_ids), Doctor.is_active.is_(True))
        .group_by(Doctor.department_id)
    ).all()
    doc_counts = {int(did): int(cnt or 0) for did, cnt in doc_rows}

    booked_slot_ids_subq = select(Appointment.slot_id).where(
        Appointment.booking_status != "cancelled"
    )
    slot_date_filter = (
        AppointmentSlot.slot_date == target_date
        if target_date is not None
        else AppointmentSlot.slot_date >= ref_date
    )
    slot_rows = session.execute(
        select(AppointmentSlot.department_id, func.count(AppointmentSlot.id))
        .join(Doctor, AppointmentSlot.doctor_id == Doctor.id)
        .where(
            AppointmentSlot.department_id.in_(dept_ids),
            Doctor.is_active.is_(True),
            AppointmentSlot.status == "available",
            slot_date_filter,
            _not_past_slot_clause(eff_now),
            ~AppointmentSlot.id.in_(booked_slot_ids_subq),
        )
        .group_by(AppointmentSlot.department_id)
    ).all()
    slot_counts = {int(did): int(cnt or 0) for did, cnt in slot_rows}

    return [
        DepartmentOut(
            id=dept.id,
            department_code=dept.department_code,
            name=dept.name,
            description=dept.description,
            is_active=dept.is_active,
            active_doctor_count=doc_counts.get(dept.id, 0),
            available_future_slots=slot_counts.get(dept.id, 0),
        )
        for dept in depts
    ]


def _department_to_out(session: Session, dept: Department, ref_date: date) -> DepartmentOut:
    return _departments_to_out(session, [dept], ref_date)[0]


def _doctor_to_summary(doc: Doctor, dept_name: str) -> DoctorSummaryOut:
    return DoctorSummaryOut(
        id=doc.id,
        doctor_code=doc.doctor_code,
        full_name=doc.full_name,
        department_id=doc.department_id,
        department_name=dept_name,
        designation=doc.designation,
        specialization=doc.specialization,
        qualification=doc.qualification,
        years_of_experience=doc.years_of_experience,
        consultation_fee_npr=float(doc.consultation_fee_npr),
        currency=doc.currency,
        is_active=doc.is_active,
        languages_spoken=doc.languages_spoken,
    )


def _slot_to_out(slot: AppointmentSlot, doc_name: str, dept_name: str) -> SlotOut:
    return SlotOut(
        id=slot.id,
        slot_code=slot.slot_code,
        doctor_id=slot.doctor_id,
        doctor_name=doc_name,
        department_id=slot.department_id,
        department_name=dept_name,
        slot_date=slot.slot_date,
        start_time=slot.start_time,
        end_time=slot.end_time,
        session_type=slot.session_type,
        slot_duration_minutes=slot.slot_duration_minutes,
        status=slot.status,  # type: ignore[arg-type]
    )


def _patient_to_out(pat: Patient) -> PatientOut:
    muni = pat.municipality
    area = pat.location_area
    if not muni or not area:
        parsed_muni, parsed_area = parse_nepal_location(pat.address)
        muni = muni or parsed_muni
        area = area or parsed_area
    return PatientOut(
        id=pat.id,
        patient_code=pat.patient_code,
        full_name=pat.full_name,
        date_of_birth=pat.date_of_birth,
        gender=pat.gender,
        phone_number=pat.phone_number,
        email=pat.email,
        address=pat.address,
        municipality=muni,
        location_area=area,
        blood_group=pat.blood_group,
        registration_date=pat.registration_date,
        registration_type=pat.registration_type,
    )


def _summarize_histories(
    histories: list[PatientMedicalHistory],
) -> tuple[list[MedicalHistoryOut], list[str], list[str]]:
    out_items: list[MedicalHistoryOut] = []
    allergies: list[str] = []
    medications: list[str] = []
    seen_allergies: set[str] = set()
    seen_meds: set[str] = set()

    for h in histories:
        out_items.append(
            MedicalHistoryOut(
                id=h.id,
                history_code=h.history_code,
                condition_name=h.condition_name,
                condition_status=h.condition_status,
                severity=h.severity,
                current_medications=h.current_medications,
                known_allergies=h.known_allergies,
                previous_diagnoses=h.previous_diagnoses,
                previous_consultations=h.previous_consultations,
                recorded_date=h.recorded_date,
                notes=h.notes,
            )
        )
        allergy_val = (h.known_allergies or "").strip()
        if (
            allergy_val
            and allergy_val.lower() not in ("none known", "none", "n/a")
            and allergy_val.lower() not in seen_allergies
        ):
            seen_allergies.add(allergy_val.lower())
            allergies.append(allergy_val)

        med_val = (h.current_medications or "").strip()
        if (
            med_val
            and not med_val.lower().startswith("none")
            and med_val.lower() != "n/a"
            and med_val.lower() not in seen_meds
        ):
            seen_meds.add(med_val.lower())
            medications.append(med_val)

    return out_items, allergies, medications


def _next_code(session: Session, model: Any, code_attr: str, prefix: str, width: int) -> str:
    max_id = session.execute(select(func.coalesce(func.max(model.id), 0))).scalar_one() or 0
    candidate = f"{prefix}-{int(max_id) + 1:0{width}d}"
    exists = session.execute(
        select(model.id).where(getattr(model, code_attr) == candidate)
    ).scalar_one_or_none()
    if exists is not None:
        candidate = f"{prefix}-{uuid.uuid4().hex[:8].upper()}"
    return candidate


def _build_confirmation_payload(
    appt: Appointment,
    patient: Patient,
    department: Department,
    doctor: Doctor,
    slot: AppointmentSlot,
    histories: list[PatientMedicalHistory],
    pdf_path: Path,
    ref_date: date,
    auto_assigned: bool = False,
    assignment_note: Optional[str] = None,
    message: Optional[str] = None,
    request: Optional[Request] = None,
    opd_visit: Optional[OpdVisit] = None,
    tables_updated: Optional[list[str]] = None,
) -> AppointmentConfirmationResponse:
    _, allergies, _ = _summarize_histories(histories)
    rel_pdf_url = f"/api/v1/appointments/{appt.appointment_code}/confirmation.pdf"
    ticket_url = (
        str(
            request.url_for(
                "download_appointment_confirmation_pdf",
                appointment_code=appt.appointment_code,
            )
        )
        if request is not None
        else rel_pdf_url
    )
    resolved_visit = opd_visit if opd_visit is not None else getattr(appt, "visit", None)
    return AppointmentConfirmationResponse(
        appointment_id=appt.id,
        appointment_code=appt.appointment_code,
        booking_status=appt.booking_status,
        confirmation_status=appt.confirmation_status,
        booking_channel=appt.booking_channel,
        booking_timestamp=appt.booking_timestamp,
        patient=_patient_to_out(patient),
        department=DepartmentOut(
            id=department.id,
            department_code=department.department_code,
            name=department.name,
            description=department.description,
            is_active=department.is_active,
            active_doctor_count=1,
            available_future_slots=0,
        ),
        doctor=_doctor_to_summary(doctor, department.name),
        slot_id=slot.id,
        appointment_date=appt.appointment_date,
        appointment_time=appt.appointment_time,
        slot_end_time=slot.end_time,
        slot_duration_minutes=slot.slot_duration_minutes,
        consultation_fee_npr=float(doctor.consultation_fee_npr),
        currency=doctor.currency,
        reason_for_visit=appt.reason_for_visit,
        auto_assigned=auto_assigned,
        assignment_note=assignment_note,
        confirmation_pdf_url=rel_pdf_url,
        ticket_download_url=ticket_url,
        confirmation_pdf_path=str(pdf_path),
        visit_code=resolved_visit.visit_code if resolved_visit else None,
        visit_status=resolved_visit.visit_status if resolved_visit else None,
        tables_updated=tables_updated or [],
        message=message
        or (
            f"Appointment {appt.appointment_code} confirmed with {doctor.full_name} "
            f"({department.name}) on {appt.appointment_date} at {appt.appointment_time}. "
            f"Download your confirmation PDF via confirmation_pdf_url."
        ),
    )


def _render_confirmation_pdf_for_appointment(
    appt: Appointment,
    patient: Patient,
    department: Department,
    doctor: Doctor,
    slot: AppointmentSlot,
    histories: list[PatientMedicalHistory],
    confirmations_dir: Path,
) -> Path:
    _, allergies, _ = _summarize_histories(histories)
    return generate_appointment_confirmation_pdf(
        {
            "appointment_code": appt.appointment_code,
            "booking_status": appt.booking_status,
            "confirmation_status": appt.confirmation_status,
            "booking_channel": appt.booking_channel,
            "booking_timestamp": appt.booking_timestamp.strftime("%Y-%m-%d %H:%M:%S UTC"),
            "patient_name": patient.full_name,
            "patient_code": patient.patient_code,
            "patient_phone": patient.phone_number,
            "patient_email": patient.email,
            "allergy_summary": allergies,
            "department_name": department.name,
            "doctor_name": doctor.full_name,
            "doctor_designation": doctor.designation,
            "doctor_qualification": doctor.qualification,
            "appointment_date": appt.appointment_date.isoformat(),
            "appointment_time": appt.appointment_time.strftime("%H:%M"),
            "slot_end_time": slot.end_time.strftime("%H:%M"),
            "slot_duration_minutes": slot.slot_duration_minutes,
            "consultation_fee_npr": float(doctor.consultation_fee_npr),
            "currency": doctor.currency,
            "reason_for_visit": appt.reason_for_visit,
        },
        output_dir=confirmations_dir,
    )


def create_app(
    engine: Optional[Engine] = None,
    confirmations_dir: Optional[Path] = None,
) -> FastAPI:
    """Create and configure the Hospital OPD Patient Booking FastAPI application."""
    owns_engine = engine is None

    @asynccontextmanager
    async def lifespan(fastapi_app: FastAPI) -> Iterator[None]:
        active_engine = engine or get_hospital_engine()
        init_schema(active_engine)
        fastapi_app.state.engine = active_engine
        fastapi_app.state.session_factory = get_session_factory(active_engine)
        fastapi_app.state.confirmations_dir = confirmations_dir or DEFAULT_CONFIRMATIONS_DIR
        fastapi_app.state.marker = GeneratorConfig.from_env().demo_source_marker
        try:
            yield
        finally:
            if owns_engine:
                active_engine.dispose()

    fastapi_app = FastAPI(
        title="Nepal Mediciti OPD Patient Appointment API",
        version="1.0.0",
        description=(
            "FastAPI backend supporting the External Patient Appointment Booking Agent "
            "workflow (symptom triage, doctor & slot discovery, patient lookup/registration, "
            "appointment review, atomic booking with PDF confirmation, lab reports, and health packages)."
        ),
        lifespan=lifespan,
    )

    fastapi_app.add_middleware(
        CORSMiddleware,
        allow_origins=_load_cors_origins(),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["*"],
    )

    # ------------------------------------------------------------------
    # Health
    # ------------------------------------------------------------------
    @fastapi_app.get("/api/v1/health", response_model=HealthCheckResponse, tags=["System"])
    def health_check(db: Session = Depends(_get_db)) -> HealthCheckResponse:
        db.execute(select(1))
        cfg = get_hospital_connection_config()
        return HealthCheckResponse(
            status="ok",
            database=str(cfg.get("database") or "hospital_opd_demo"),
            connection=str(cfg.get("name") or "unknown"),
        )

    # ------------------------------------------------------------------
    # Steps 1 & 2: Symptom Triage & Department/Doctor Recommendation
    # ------------------------------------------------------------------
    @fastapi_app.post(
        "/api/v1/triage/recommend",
        response_model=TriageResponse,
        tags=["1. Triage & Recommendations"],
    )
    def triage_and_recommend(
        payload: TriageRequest,
        db: Session = Depends(_get_db),
    ) -> TriageResponse:
        now_dt = _current_hospital_now()
        today = now_dt.date()
        target_date = payload.preferred_date
        booked_slot_ids_subq = select(Appointment.slot_id).where(
            Appointment.booking_status != "cancelled"
        )
        slot_date_filter = (
            AppointmentSlot.slot_date == target_date
            if target_date
            else AppointmentSlot.slot_date >= today
        )
        not_past_filter = _not_past_slot_clause(now_dt)
        avail_doc_dept_rows = db.execute(
            select(AppointmentSlot.doctor_id, AppointmentSlot.department_id)
            .join(Doctor, AppointmentSlot.doctor_id == Doctor.id)
            .join(Department, AppointmentSlot.department_id == Department.id)
            .where(
                Doctor.is_active.is_(True),
                Department.is_active.is_(True),
                AppointmentSlot.status == "available",
                slot_date_filter,
                not_past_filter,
                ~AppointmentSlot.id.in_(booked_slot_ids_subq),
            )
            .distinct()
        ).all()
        doc_ids_with_slots = {int(doc_id) for doc_id, _ in avail_doc_dept_rows}
        dept_ids_with_slots = {int(dept_id) for _, dept_id in avail_doc_dept_rows}

        def _build_recommended_doctors(
            docs: list[Doctor], dept_map: dict[int, Department]
        ) -> list[RecommendedDoctorOut]:
            if not docs:
                return []
            doc_ids = [d.id for d in docs if d.id in doc_ids_with_slots]
            if not doc_ids:
                return []
            slot_query = (
                select(AppointmentSlot)
                .where(
                    AppointmentSlot.doctor_id.in_(doc_ids),
                    AppointmentSlot.status == "available",
                    slot_date_filter,
                    not_past_filter,
                    ~AppointmentSlot.id.in_(booked_slot_ids_subq),
                )
                .order_by(AppointmentSlot.slot_date.asc(), AppointmentSlot.start_time.asc())
            )
            avail_slots = list(db.execute(slot_query).scalars().all())
            slots_by_doc: dict[int, list[AppointmentSlot]] = {}
            for sl in avail_slots:
                slots_by_doc.setdefault(sl.doctor_id, []).append(sl)

            recs: list[RecommendedDoctorOut] = []
            for d in docs:
                d_slots = slots_by_doc.get(d.id, [])
                if not d_slots:
                    continue
                dept = dept_map.get(d.department_id)
                if dept is None:
                    continue
                next_sl = _slot_to_out(d_slots[0], d.full_name, dept.name)
                recs.append(
                    RecommendedDoctorOut(
                        doctor=_doctor_to_summary(d, dept.name),
                        next_available_slot=next_sl,
                        upcoming_available_count=len(d_slots),
                    )
                )
            recs.sort(
                key=lambda r: (
                    r.upcoming_available_count > 0,
                    r.upcoming_available_count,
                    r.doctor.years_of_experience,
                ),
                reverse=True,
            )
            return recs[: payload.limit_doctors]

        active_depts = list(
            db.execute(select(Department).where(Department.is_active.is_(True))).scalars().all()
        )
        bookable_depts = sorted(
            (d for d in active_depts if d.id in dept_ids_with_slots),
            key=lambda d: (d.name.lower(), d.id),
        )
        bookable_dept_by_id = {d.id: d for d in bookable_depts}
        available_departments_out = _departments_to_out(
            db, bookable_depts, today, target_date=target_date, now_dt=now_dt
        )
        dept_out_by_id = {d.id: d for d in available_departments_out}

        # Case A: Patient requested a specific doctor by name
        if payload.doctor_name and payload.doctor_name.strip():
            q_name = payload.doctor_name.strip()
            matched_docs: list[Doctor] = []
            if doc_ids_with_slots:
                matched_docs = list(
                    db.execute(
                        select(Doctor)
                        .where(
                            Doctor.is_active.is_(True),
                            Doctor.id.in_(doc_ids_with_slots),
                            Doctor.full_name.ilike(f"%{q_name}%"),
                        )
                        .order_by(Doctor.years_of_experience.desc())
                        .limit(payload.limit_doctors)
                    ).scalars().all()
                )
                if not matched_docs:
                    # Strip honorifics (e.g. "Dr. Sharma" -> ["sharma"]) and match all remaining tokens
                    cleaned_tokens = [
                        tok
                        for tok in re.split(r"[^a-z0-9]+", q_name.lower())
                        if len(tok) >= 2 and tok not in ("dr", "prof", "pt", "mr", "ms", "mrs", "dietician")
                    ]
                    if cleaned_tokens:
                        token_filters = [Doctor.full_name.ilike(f"%{tok}%") for tok in cleaned_tokens]
                        matched_docs = list(
                            db.execute(
                                select(Doctor)
                                .where(
                                    Doctor.is_active.is_(True),
                                    Doctor.id.in_(doc_ids_with_slots),
                                    and_(*token_filters),
                                )
                                .order_by(Doctor.years_of_experience.desc())
                                .limit(payload.limit_doctors)
                            ).scalars().all()
                        )
            recs = _build_recommended_doctors(matched_docs, bookable_dept_by_id)
            if not recs:
                return TriageResponse(
                    matched_by="doctor_preference",
                    disclaimer=NON_DIAGNOSTIC_DISCLAIMER,
                    recommended_department=None,
                    recommended_departments=[],
                    available_departments=available_departments_out,
                    matched_symptoms=[],
                    recommended_doctors=[],
                    message=(
                        f"No active doctor matching '{q_name}' currently has available appointment slots. "
                        "Please try another doctor, date, or choose from available_departments."
                    ),
                )
            rec_dept_ids = list(dict.fromkeys(r.doctor.department_id for r in recs))
            rec_depts_out = [dept_out_by_id[did] for did in rec_dept_ids if did in dept_out_by_id]
            return TriageResponse(
                matched_by="doctor_preference",
                disclaimer=NON_DIAGNOSTIC_DISCLAIMER,
                recommended_department=rec_depts_out[0] if rec_depts_out else None,
                recommended_departments=rec_depts_out,
                available_departments=available_departments_out,
                matched_symptoms=[],
                recommended_doctors=recs,
                message=f"Found {len(recs)} doctor(s) matching '{q_name}' with available slots.",
            )

        # Case B: Patient requested a department directly
        if payload.department_name and payload.department_name.strip():
            q_dept = payload.department_name.strip()
            q_low = q_dept.lower()
            matched_depts: list[Department] = []
            if bookable_depts:
                direct_ranked: list[tuple[int, int, Department]] = []
                for d in bookable_depts:
                    d_low = d.name.lower()
                    if d_low == q_low:
                        direct_ranked.append((0, d.id, d))
                    elif d_low.startswith(q_low):
                        direct_ranked.append((1, d.id, d))
                    elif q_low in d_low:
                        direct_ranked.append((2, d.id, d))
                if direct_ranked:
                    direct_ranked.sort(key=lambda item: (item[0], item[1]))
                    matched_depts = [item[2] for item in direct_ranked]
                else:
                    # Fallback token match (e.g. "cardiologist" -> "Cardiology")
                    tokens = [t for t in re.split(r"[^a-z0-9]+", q_low) if len(t) >= 4]
                    token_ranked: list[tuple[int, int, int, Department]] = []
                    for d in bookable_depts:
                        d_low = d.name.lower()
                        if any(t[:5] in d_low for t in tokens):
                            prefix_rank = 0 if any(d_low.startswith(t[:5]) for t in tokens) else 1
                            token_ranked.append((prefix_rank, len(d.name), d.id, d))
                    if token_ranked:
                        token_ranked.sort(key=lambda item: (item[0], item[1], item[2]))
                        matched_depts = [item[3] for item in token_ranked]

            if not matched_depts:
                return TriageResponse(
                    matched_by="department_preference",
                    disclaimer=NON_DIAGNOSTIC_DISCLAIMER,
                    recommended_department=None,
                    recommended_departments=[],
                    available_departments=available_departments_out,
                    matched_symptoms=[],
                    recommended_doctors=[],
                    message=(
                        f"No active department with available appointment slots matched '{q_dept}'. "
                        "Please choose from available_departments or list /api/v1/departments to see available specialties."
                    ),
                )

            matched_dept = matched_depts[0]
            docs = list(
                db.execute(
                    select(Doctor)
                    .where(
                        Doctor.department_id == matched_dept.id,
                        Doctor.is_active.is_(True),
                        Doctor.id.in_(doc_ids_with_slots),
                    )
                    .order_by(Doctor.years_of_experience.desc())
                ).scalars().all()
            )
            recs = _build_recommended_doctors(docs, {matched_dept.id: matched_dept})
            if not recs:
                return TriageResponse(
                    matched_by="department_preference",
                    disclaimer=NON_DIAGNOSTIC_DISCLAIMER,
                    recommended_department=None,
                    recommended_departments=[],
                    available_departments=available_departments_out,
                    matched_symptoms=[],
                    recommended_doctors=[],
                    message=f"No doctors in {matched_dept.name} currently have available appointment slots.",
                )
            rec_depts_out = [dept_out_by_id[d.id] for d in matched_depts if d.id in dept_out_by_id]
            return TriageResponse(
                matched_by="department_preference",
                disclaimer=NON_DIAGNOSTIC_DISCLAIMER,
                recommended_department=rec_depts_out[0] if rec_depts_out else None,
                recommended_departments=rec_depts_out,
                available_departments=available_departments_out,
                matched_symptoms=[],
                recommended_doctors=recs,
                message=f"Showing specialists in {matched_dept.name} and their upcoming available slots.",
            )

        # Case C: Symptom triage
        if not bookable_depts:
            return TriageResponse(
                matched_by="symptom_triage",
                disclaimer=NON_DIAGNOSTIC_DISCLAIMER,
                recommended_department=None,
                recommended_departments=[],
                available_departments=[],
                matched_symptoms=[],
                recommended_doctors=[],
                message="No departments or doctors currently have available appointment slots for the requested timeframe.",
            )

        symptom_text = (payload.symptoms or "").strip().lower()
        norm_input = _normalize_symptom_text(symptom_text)
        symptom_tokens = _extract_symptom_tokens(norm_input)
        mappings = list(
            db.execute(
                select(SymptomDepartmentMapping)
                .join(Department, SymptomDepartmentMapping.department_id == Department.id)
                .where(
                    Department.is_active.is_(True),
                    Department.id.in_(dept_ids_with_slots),
                )
            ).scalars().all()
        )

        exact_dept_scores: dict[int, int] = {}
        exact_matched_by_dept: dict[int, list[str]] = {}
        token_dept_scores: dict[int, int] = {}
        token_matched_by_dept: dict[int, list[str]] = {}

        for mp in mappings:
            kw_low = mp.symptom_keyword.lower()
            norm_kw = _normalize_symptom_text(kw_low)
            if kw_low in symptom_text or norm_kw in norm_input:
                score = mp.priority_weight * 3
                exact_dept_scores[mp.department_id] = (
                    exact_dept_scores.get(mp.department_id, 0) + score
                )
                exact_matched_by_dept.setdefault(mp.department_id, []).append(
                    mp.symptom_keyword
                )
            else:
                kw_tokens = _extract_symptom_tokens(norm_kw)
                overlap = symptom_tokens & kw_tokens
                if overlap:
                    score = mp.priority_weight * len(overlap)
                    token_dept_scores[mp.department_id] = (
                        token_dept_scores.get(mp.department_id, 0) + score
                    )
                    token_matched_by_dept.setdefault(mp.department_id, []).append(
                        mp.symptom_keyword
                    )

        active_scores = exact_dept_scores or token_dept_scores
        active_matched = exact_matched_by_dept if exact_dept_scores else token_matched_by_dept

        if active_scores:
            ranked_dept_ids = sorted(
                active_scores.keys(),
                key=lambda did: (-active_scores[did], did),
            )
            matched_depts = [
                bookable_dept_by_id[did]
                for did in ranked_dept_ids
                if did in bookable_dept_by_id
            ]
            best_dept = matched_depts[0]
            matched_kws = list(
                dict.fromkeys(
                    kw
                    for did in ranked_dept_ids
                    for kw in active_matched.get(did, [])
                )
            )
        else:
            # Safe general medicine / internal medicine fallback among departments with slots
            best_dept = next(
                (
                    d
                    for d in bookable_depts
                    if "internal medicine" in d.name.lower() or "general medicine" in d.name.lower()
                ),
                min(bookable_depts, key=lambda d: d.id),
            )
            matched_depts = [best_dept]
            matched_kws = []

        rec_depts_out = [dept_out_by_id[d.id] for d in matched_depts if d.id in dept_out_by_id]
        docs = list(
            db.execute(
                select(Doctor)
                .where(
                    Doctor.department_id == best_dept.id,
                    Doctor.is_active.is_(True),
                    Doctor.id.in_(doc_ids_with_slots),
                )
                .order_by(Doctor.years_of_experience.desc())
            ).scalars().all()
        )
        recs = _build_recommended_doctors(docs, {best_dept.id: best_dept})
        dept_names_summary = ", ".join(d.name for d in rec_depts_out) or best_dept.name
        return TriageResponse(
            matched_by="symptom_triage",
            disclaimer=NON_DIAGNOSTIC_DISCLAIMER,
            recommended_department=rec_depts_out[0] if rec_depts_out else None,
            recommended_departments=rec_depts_out,
            available_departments=available_departments_out,
            matched_symptoms=matched_kws,
            recommended_doctors=recs,
            message=(
                f"Based on the described symptoms, {dept_names_summary} "
                f"{'are' if len(rec_depts_out) > 1 else 'is'} suggested for consultation. "
                "Please review the available doctors and timings below or choose another department from the list."
            ),
        )

    # ------------------------------------------------------------------
    # Step 3: Departments, Doctors, and Slot Availability
    # ------------------------------------------------------------------
    @fastapi_app.get(
        "/api/v1/departments",
        response_model=DepartmentListResponse,
        tags=["2. Departments & Slots"],
    )
    def list_departments(
        active_only: bool = True,
        limit: int = Query(default=50, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
        db: Session = Depends(_get_db),
    ) -> DepartmentListResponse:
        now_dt = _current_hospital_now()
        today = now_dt.date()
        stmt = select(Department)
        if active_only:
            stmt = stmt.where(Department.is_active.is_(True))
        total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one() or 0
        rows = list(
            db.execute(stmt.order_by(Department.name.asc()).limit(limit).offset(offset))
            .scalars()
            .all()
        )
        return DepartmentListResponse(
            total=int(total),
            items=_departments_to_out(db, rows, today, now_dt=now_dt),
        )

    @fastapi_app.get(
        "/api/v1/departments/{department_id}/slots",
        response_model=DepartmentSlotsResponse,
        tags=["2. Departments & Slots"],
        description=(
            "List slots for a department. When status_filter='available' and deduplicate_timings=true "
            "(default), each unique (slot_date, start_time, end_time) time range is returned once and "
            "assigned to the least-occupied active doctor on that date so the user sees no duplicate timings."
        ),
    )
    def get_department_slots(
        department_id: int,
        slot_date: Optional[date] = None,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        status_filter: str = Query(default="available", pattern="^(available|booked|unavailable|all)$"),
        deduplicate_timings: bool = Query(
            default=True,
            description=(
                "When true and status_filter='available', return one slot per unique "
                "(slot_date, start_time, end_time) assigned to the least-occupied active doctor on that date."
            ),
        ),
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
        db: Session = Depends(_get_db),
    ) -> DepartmentSlotsResponse:
        dept = db.get(Department, department_id)
        if dept is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found.")

        now_dt = _current_hospital_now()
        today = now_dt.date()
        eff_from = max(date_from, today) if date_from else (None if slot_date else today)

        base_filters = [
            AppointmentSlot.department_id == department_id,
            _not_past_slot_clause(now_dt),
        ]
        if slot_date:
            base_filters.append(AppointmentSlot.slot_date == slot_date)
        else:
            if eff_from:
                base_filters.append(AppointmentSlot.slot_date >= eff_from)
            if date_to:
                base_filters.append(AppointmentSlot.slot_date <= date_to)

        status_rows = db.execute(
            select(AppointmentSlot.status, func.count(AppointmentSlot.id))
            .where(*base_filters)
            .group_by(AppointmentSlot.status)
        ).all()
        counts_map = {st: int(cnt) for st, cnt in status_rows}
        summary = SlotAvailabilitySummary(
            total_slots=sum(counts_map.values()),
            available_slots=counts_map.get("available", 0),
            booked_slots=counts_map.get("booked", 0),
            unavailable_slots=counts_map.get("unavailable", 0),
        )

        if status_filter == "available" and deduplicate_timings:
            booked_slot_ids_subq = select(Appointment.slot_id).where(
                Appointment.booking_status != "cancelled"
            )
            candidate_rows = db.execute(
                select(AppointmentSlot, Doctor.full_name)
                .join(Doctor, AppointmentSlot.doctor_id == Doctor.id)
                .where(
                    *base_filters,
                    Doctor.is_active.is_(True),
                    AppointmentSlot.status == "available",
                    ~AppointmentSlot.id.in_(booked_slot_ids_subq),
                )
                .order_by(
                    AppointmentSlot.slot_date.asc(),
                    AppointmentSlot.start_time.asc(),
                    AppointmentSlot.end_time.asc(),
                    AppointmentSlot.id.asc(),
                )
            ).all()

            if not candidate_rows:
                rows = []
            else:
                candidate_doc_ids = {sl.doctor_id for sl, _ in candidate_rows}
                candidate_dates = {sl.slot_date for sl, _ in candidate_rows}

                booked_slot_rows = db.execute(
                    select(
                        AppointmentSlot.doctor_id,
                        AppointmentSlot.slot_date,
                        func.count(AppointmentSlot.id),
                    )
                    .where(
                        AppointmentSlot.doctor_id.in_(candidate_doc_ids),
                        AppointmentSlot.slot_date.in_(candidate_dates),
                        AppointmentSlot.status == "booked",
                    )
                    .group_by(AppointmentSlot.doctor_id, AppointmentSlot.slot_date)
                ).all()
                booked_slot_counts = {
                    (int(did), s_date): int(cnt or 0) for did, s_date, cnt in booked_slot_rows
                }

                active_appt_rows = db.execute(
                    select(
                        Appointment.doctor_id,
                        Appointment.appointment_date,
                        func.count(Appointment.id),
                    )
                    .where(
                        Appointment.doctor_id.in_(candidate_doc_ids),
                        Appointment.appointment_date.in_(candidate_dates),
                        Appointment.booking_status != "cancelled",
                    )
                    .group_by(Appointment.doctor_id, Appointment.appointment_date)
                ).all()
                active_appt_counts = {
                    (int(did), a_date): int(cnt or 0) for did, a_date, cnt in active_appt_rows
                }

                avail_counts: dict[tuple[int, date], int] = {}
                slots_by_time: dict[tuple[date, Any, Any], list[tuple[AppointmentSlot, str]]] = {}
                for sl, doc_name in candidate_rows:
                    doc_day_key = (sl.doctor_id, sl.slot_date)
                    avail_counts[doc_day_key] = avail_counts.get(doc_day_key, 0) + 1
                    time_key = (sl.slot_date, sl.start_time, sl.end_time)
                    slots_by_time.setdefault(time_key, []).append((sl, doc_name))

                deduped_rows = [
                    min(
                        slots_by_time[time_key],
                        key=lambda item: (
                            max(
                                booked_slot_counts.get((item[0].doctor_id, item[0].slot_date), 0),
                                active_appt_counts.get((item[0].doctor_id, item[0].slot_date), 0),
                            ),
                            -avail_counts.get((item[0].doctor_id, item[0].slot_date), 0),
                            item[0].doctor_id,
                            item[0].id,
                        ),
                    )
                    for time_key in sorted(slots_by_time.keys())
                ]
                rows = deduped_rows[offset : offset + limit]
        else:
            slot_filters = list(base_filters)
            if status_filter != "all":
                slot_filters.append(AppointmentSlot.status == status_filter)

            rows = db.execute(
                select(AppointmentSlot, Doctor.full_name)
                .join(Doctor, AppointmentSlot.doctor_id == Doctor.id)
                .where(*slot_filters)
                .order_by(
                    AppointmentSlot.slot_date.asc(),
                    AppointmentSlot.start_time.asc(),
                    Doctor.full_name.asc(),
                )
                .limit(limit)
                .offset(offset)
            ).all()

        return DepartmentSlotsResponse(
            department=_department_to_out(db, dept, today),
            summary=summary,
            slots=[_slot_to_out(sl, doc_name, dept.name) for sl, doc_name in rows],
        )

    @fastapi_app.get(
        "/api/v1/doctors",
        response_model=DoctorListResponse,
        tags=["2. Departments & Slots"],
    )
    def list_doctors(
        department_id: Optional[int] = None,
        search: Optional[str] = Query(default=None, max_length=120),
        language: Optional[str] = Query(default=None, max_length=40),
        active_only: bool = True,
        limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
        db: Session = Depends(_get_db),
    ) -> DoctorListResponse:
        stmt = select(Doctor, Department.name).join(
            Department, Doctor.department_id == Department.id
        )
        if active_only:
            stmt = stmt.where(Doctor.is_active.is_(True))
        if department_id is not None:
            stmt = stmt.where(Doctor.department_id == department_id)
        if search and search.strip():
            pat = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    Doctor.full_name.ilike(pat),
                    Doctor.specialization.ilike(pat),
                    Doctor.qualification.ilike(pat),
                )
            )
        if language and language.strip():
            stmt = stmt.where(Doctor.languages_spoken.ilike(f"%{language.strip()}%"))

        total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one() or 0
        rows = db.execute(
            stmt.order_by(Doctor.full_name.asc()).limit(limit).offset(offset)
        ).all()
        return DoctorListResponse(
            total=int(total),
            items=[_doctor_to_summary(doc, dept_name) for doc, dept_name in rows],
        )

    def _build_doctor_detail_out(
        db: Session,
        doc: Doctor,
        dept_name: str,
        now_dt: datetime,
    ) -> DoctorDetailOut:
        schedules = list(
            db.execute(
                select(DoctorSchedule)
                .where(DoctorSchedule.doctor_id == doc.id)
                .order_by(DoctorSchedule.day_of_week.asc(), DoctorSchedule.opd_start_time.asc())
            )
            .scalars()
            .all()
        )
        slot_counts = dict(
            db.execute(
                select(AppointmentSlot.status, func.count(AppointmentSlot.id))
                .where(
                    AppointmentSlot.doctor_id == doc.id,
                    _not_past_slot_clause(now_dt),
                )
                .group_by(AppointmentSlot.status)
            ).all()
        )
        return DoctorDetailOut(
            **_doctor_to_summary(doc, dept_name).model_dump(),
            profile_url=doc.profile_url,
            biography=doc.biography,
            clinical_interests=doc.clinical_interests,
            schedules=[
                DoctorScheduleOut(
                    id=sc.id,
                    day_of_week=sc.day_of_week,
                    day_name=sc.day_name,
                    session_type=sc.session_type,
                    opd_start_time=sc.opd_start_time,
                    opd_end_time=sc.opd_end_time,
                    slot_duration_minutes=sc.slot_duration_minutes,
                    is_working_day=sc.is_working_day,
                    is_reduced_hours=sc.is_reduced_hours,
                )
                for sc in schedules
            ],
            available_future_slots=int(slot_counts.get("available", 0)),
            booked_future_slots=int(slot_counts.get("booked", 0)),
        )

    @fastapi_app.get(
        "/api/v1/doctors/{doctor_id}",
        response_model=DoctorDetailOut,
        tags=["2. Departments & Slots"],
    )
    def get_doctor_detail(
        doctor_id: int,
        db: Session = Depends(_get_db),
    ) -> DoctorDetailOut:
        row = db.execute(
            select(Doctor, Department.name)
            .join(Department, Doctor.department_id == Department.id)
            .where(Doctor.id == doctor_id)
        ).first()
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor not found.")
        doc, dept_name = row
        return _build_doctor_detail_out(db, doc, dept_name, _current_hospital_now())

    @fastapi_app.get(
        "/api/v1/doctors/{doctor_id}/slots",
        response_model=DoctorSlotsResponse,
        tags=["2. Departments & Slots"],
    )
    def get_doctor_slots(
        doctor_id: int,
        slot_date: Optional[date] = None,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        session_type: Optional[str] = Query(default=None, max_length=20),
        status_filter: str = Query(default="available", pattern="^(available|booked|unavailable|all)$"),
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
        db: Session = Depends(_get_db),
    ) -> DoctorSlotsResponse:
        row = db.execute(
            select(Doctor, Department.name)
            .join(Department, Doctor.department_id == Department.id)
            .where(Doctor.id == doctor_id)
        ).first()
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor not found.")
        doc, dept_name = row

        now_dt = _current_hospital_now()
        today = now_dt.date()
        eff_from = max(date_from, today) if date_from else (None if slot_date else today)

        base_filters = [
            AppointmentSlot.doctor_id == doctor_id,
            _not_past_slot_clause(now_dt),
        ]
        if slot_date:
            base_filters.append(AppointmentSlot.slot_date == slot_date)
        else:
            if eff_from:
                base_filters.append(AppointmentSlot.slot_date >= eff_from)
            if date_to:
                base_filters.append(AppointmentSlot.slot_date <= date_to)
        if session_type:
            base_filters.append(AppointmentSlot.session_type == session_type)

        status_rows = db.execute(
            select(AppointmentSlot.status, func.count(AppointmentSlot.id))
            .where(*base_filters)
            .group_by(AppointmentSlot.status)
        ).all()
        counts_map = {st: int(cnt) for st, cnt in status_rows}
        summary = SlotAvailabilitySummary(
            total_slots=sum(counts_map.values()),
            available_slots=counts_map.get("available", 0),
            booked_slots=counts_map.get("booked", 0),
            unavailable_slots=counts_map.get("unavailable", 0),
        )

        slot_filters = list(base_filters)
        if status_filter != "all":
            slot_filters.append(AppointmentSlot.status == status_filter)

        slots = list(
            db.execute(
                select(AppointmentSlot)
                .where(*slot_filters)
                .order_by(AppointmentSlot.slot_date.asc(), AppointmentSlot.start_time.asc())
                .limit(limit)
                .offset(offset)
            )
            .scalars()
            .all()
        )
        return DoctorSlotsResponse(
            doctor=_doctor_to_summary(doc, dept_name),
            summary=summary,
            slots=[_slot_to_out(sl, doc.full_name, dept_name) for sl in slots],
        )

    # ------------------------------------------------------------------
    # Step 4: Patient Lookup & New Patient Registration
    # ------------------------------------------------------------------
    @fastapi_app.post(
        "/api/v1/patients/lookup",
        response_model=PatientLookupResponse,
        tags=["3. Patients & Medical History"],
        description=(
            "Look up an existing patient by patient_code OR by (phone_number and date_of_birth). "
            "When exists=false (next_action='register_new_patient'), the caller/agent MUST ask the "
            "patient directly for all required_registration_fields (full_name, date_of_birth, gender, "
            "phone_number, address) before calling POST /api/v1/patients and must never fabricate "
            "placeholder values."
        ),
    )
    def lookup_patient(
        payload: PatientLookupRequest,
        db: Session = Depends(_get_db),
    ) -> PatientLookupResponse:
        patient: Optional[Patient] = None
        if payload.patient_code is not None:
            patient = db.execute(
                select(Patient).where(
                    func.upper(Patient.patient_code) == payload.patient_code.upper()
                )
            ).scalar_one_or_none()
        elif payload.phone_number is not None and payload.date_of_birth is not None:
            target_raw = payload.phone_number
            target_core = _extract_nepal_phone_core(target_raw)
            candidates = list(
                db.execute(
                    select(Patient)
                    .where(Patient.date_of_birth == payload.date_of_birth)
                    .order_by(Patient.id.asc())
                )
                .scalars()
                .all()
            )
            for cand in candidates:
                if cand.phone_number.strip() == target_raw or (
                    target_core and _extract_nepal_phone_core(cand.phone_number) == target_core
                ):
                    patient = cand
                    break

        if patient is None:
            return PatientLookupResponse(
                exists=False,
                patient=None,
                medical_histories=[],
                allergy_summary=[],
                medication_summary=[],
                next_action="register_new_patient",
                required_registration_fields=list(REQUIRED_PATIENT_REGISTRATION_FIELDS),
                optional_registration_fields=list(OPTIONAL_PATIENT_REGISTRATION_FIELDS),
                message=(
                    "No existing patient record found. Ask the patient directly for all required "
                    "basic information (full_name, date_of_birth, gender, phone_number, address) "
                    "before calling POST /api/v1/patients. Optional fields (email, blood_group, "
                    "existing_conditions, known_allergies, current_medications, medical_history_notes) "
                    "are NOT required and may be omitted if the patient has nothing to add. Do not "
                    "guess or use placeholder values."
                ),
            )

        histories = list(
            db.execute(
                select(PatientMedicalHistory)
                .where(PatientMedicalHistory.patient_id == patient.id)
                .order_by(PatientMedicalHistory.recorded_date.desc())
            )
            .scalars()
            .all()
        )
        hist_out, allergies, meds = _summarize_histories(histories)
        return PatientLookupResponse(
            exists=True,
            patient=_patient_to_out(patient),
            medical_histories=hist_out,
            allergy_summary=allergies,
            medication_summary=meds,
            next_action="use_existing_patient",
            required_registration_fields=[],
            optional_registration_fields=[],
            message=f"Existing patient record found for {patient.full_name} ({patient.patient_code}).",
        )

    @fastapi_app.get(
        "/api/v1/patients/{patient_id}",
        response_model=PatientLookupResponse,
        tags=["3. Patients & Medical History"],
    )
    def get_patient_detail(
        patient_id: int,
        db: Session = Depends(_get_db),
    ) -> PatientLookupResponse:
        patient = db.get(Patient, patient_id)
        if patient is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found.")
        histories = list(
            db.execute(
                select(PatientMedicalHistory)
                .where(PatientMedicalHistory.patient_id == patient.id)
                .order_by(PatientMedicalHistory.recorded_date.desc())
            )
            .scalars()
            .all()
        )
        hist_out, allergies, meds = _summarize_histories(histories)
        return PatientLookupResponse(
            exists=True,
            patient=_patient_to_out(patient),
            medical_histories=hist_out,
            allergy_summary=allergies,
            medication_summary=meds,
            next_action="use_existing_patient",
            required_registration_fields=[],
            optional_registration_fields=[],
            message=f"Patient details retrieved for {patient.full_name} ({patient.patient_code}).",
        )

    @fastapi_app.post(
        "/api/v1/patients",
        response_model=PatientLookupResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["3. Patients & Medical History"],
        description=(
            "Register a new patient. Basic information (full_name, date_of_birth, gender, "
            "phone_number, address) is strictly required and must be collected directly from the "
            "patient before calling this endpoint. Blank, invalid, or placeholder values are "
            "rejected with HTTP 422. Medical history fields (medical_history_notes, "
            "current_medications, known_allergies, existing_conditions, medical_histories) and "
            "email/blood_group are optional (not required) and may be omitted or left null/empty."
        ),
    )
    def register_new_patient(
        payload: PatientCreateRequest,
        request: Request,
        db: Session = Depends(_get_db),
    ) -> PatientLookupResponse:
        raw_phone = payload.phone_number.strip()
        canonical_phone = _canonicalize_nepal_phone(raw_phone)
        digit_variants = _nepal_phone_digit_variants(raw_phone)
        email = payload.email.strip() if payload.email and payload.email.strip() else None

        cleaned_phone_col = func.replace(
            func.replace(
                func.replace(func.replace(Patient.phone_number, "-", ""), " ", ""),
                "+",
                "",
            ),
            "(",
            "",
        )
        cleaned_phone_col = func.replace(cleaned_phone_col, ")", "")
        phone_filters = [Patient.phone_number.in_({raw_phone, canonical_phone})]
        if digit_variants:
            phone_filters.append(cleaned_phone_col.in_(digit_variants))

        existing_phone = db.execute(
            select(Patient.id).where(or_(*phone_filters))
        ).scalar_one_or_none()
        if existing_phone is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"A patient with phone_number '{canonical_phone}' is already registered.",
            )
        if email:
            existing_email = db.execute(
                select(Patient.id).where(func.lower(Patient.email) == email.lower())
            ).scalar_one_or_none()
            if existing_email is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"A patient with email '{email}' is already registered.",
                )

        today = date.today()
        if payload.date_of_birth > today:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="date_of_birth cannot be in the future.",
            )

        marker = getattr(request.app.state, "marker", "DEMO_SYNTHETIC_HOSPITAL_OPD")
        patient_code = _next_code(db, Patient, "patient_code", "PAT", 4)
        municipality, location_area = parse_nepal_location(payload.address)
        patient = Patient(
            patient_code=patient_code,
            full_name=payload.full_name.strip(),
            date_of_birth=payload.date_of_birth,
            gender=payload.gender,
            phone_number=canonical_phone,
            email=email,
            address=payload.address.strip(),
            municipality=municipality,
            location_area=location_area,
            blood_group=payload.blood_group,
            registration_date=today,
            registration_type="new",
            data_source=marker,
        )
        db.add(patient)
        db.flush()

        histories_to_insert: list[PatientMedicalHistory] = []
        history_entries = list(payload.medical_histories)

        # Merge convenience condition/allergy/medication/notes fields if provided
        if not history_entries and (
            payload.existing_conditions
            or (payload.known_allergies and payload.known_allergies.strip())
            or (payload.current_medications and payload.current_medications.strip())
            or (payload.medical_history_notes and payload.medical_history_notes.strip())
        ):
            cond_names = payload.existing_conditions or ["Intake Allergy & Medication Baseline"]
            for cond in cond_names:
                history_entries.append(
                    {
                        "condition_name": cond.strip(),
                        "condition_status": "active",
                        "severity": "mild",
                        "current_medications": (payload.current_medications or "").strip() or "None reported",
                        "known_allergies": (payload.known_allergies or "").strip() or "None known",
                        "previous_diagnoses": "Reported during new patient registration",
                        "previous_consultations": "Initial intake",
                        "recorded_date": today,
                        "notes": (payload.medical_history_notes or "").strip() or None,
                    }
                )
        else:
            history_entries = [h.model_dump() for h in history_entries]

        for entry in history_entries:
            h_code = _next_code(db, PatientMedicalHistory, "history_code", "HIS", 4)
            mh = PatientMedicalHistory(
                history_code=h_code,
                patient_id=patient.id,
                condition_name=entry["condition_name"],
                condition_status=entry["condition_status"],
                severity=entry["severity"],
                current_medications=(entry.get("current_medications") or "").strip() or "None reported",
                known_allergies=(entry.get("known_allergies") or "").strip() or "None known",
                previous_diagnoses=entry["previous_diagnoses"],
                previous_consultations=entry["previous_consultations"],
                recorded_date=entry["recorded_date"] or today,
                notes=(
                    (entry.get("notes") or "").strip()
                    or "[SYNTHETIC DEMO RECORD] Recorded via patient booking API intake."
                ),
                is_synthetic=True,
                data_source=marker,
            )
            db.add(mh)
            db.flush()
            histories_to_insert.append(mh)

        db.commit()
        hist_out, allergies, meds = _summarize_histories(histories_to_insert)
        return PatientLookupResponse(
            exists=True,
            patient=_patient_to_out(patient),
            medical_histories=hist_out,
            allergy_summary=allergies,
            medication_summary=meds,
            next_action="use_existing_patient",
            required_registration_fields=[],
            optional_registration_fields=[],
            message=f"Registered new patient {patient.full_name} ({patient.patient_code}).",
        )

    # ------------------------------------------------------------------
    # Steps 5 & 6: Preview, Booking Confirmation, PDF Download & Cancel
    # ------------------------------------------------------------------
    def _find_active_department_by_name(
        db: Session,
        raw_name: str,
        active_depts: Optional[list[Department]] = None,
    ) -> Optional[Department]:
        q_dept = raw_name.strip()
        if not q_dept:
            return None
        matched = db.execute(
            select(Department)
            .where(Department.is_active.is_(True), Department.name.ilike(f"%{q_dept}%"))
            .order_by(Department.id.asc())
            .limit(1)
        ).scalar_one_or_none()
        if matched is not None:
            return matched

        pool = (
            active_depts
            if active_depts is not None
            else list(db.execute(select(Department).where(Department.is_active.is_(True))).scalars().all())
        )
        tokens = [t for t in re.split(r"[^a-z0-9]+", q_dept.lower()) if len(t) >= 4]
        for dept in pool:
            d_low = dept.name.lower()
            if any(t[:5] in d_low for t in tokens):
                return dept
        return None

    def _resolve_active_department(
        db: Session,
        department_id: Optional[int],
        department_name: Optional[str],
    ) -> Department:
        dept_by_id: Optional[Department] = None
        if department_id is not None:
            dept_by_id = db.get(Department, department_id)
            if dept_by_id is None or not dept_by_id.is_active:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Active department not found.",
                )

        dept_by_name: Optional[Department] = None
        if department_name and department_name.strip():
            dept_by_name = _find_active_department_by_name(db, department_name)
            if dept_by_name is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"No active department matched '{department_name.strip()}'.",
                )

        if dept_by_id is not None and dept_by_name is not None and dept_by_id.id != dept_by_name.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Provided department_id and department_name refer to different departments.",
            )

        resolved = dept_by_id or dept_by_name
        if resolved is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Active department not found.",
            )
        return resolved

    def _resolve_booking_entities(
        db: Session,
        payload: AppointmentPreviewRequest,
        lock_slot: bool = False,
    ) -> tuple[
        Patient,
        Doctor,
        Department,
        AppointmentSlot,
        list[PatientMedicalHistory],
        bool,
        Optional[str],
    ]:
        patient = db.get(Patient, payload.patient_id)
        if patient is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found.")

        histories = list(
            db.execute(
                select(PatientMedicalHistory).where(
                    PatientMedicalHistory.patient_id == patient.id
                )
            )
            .scalars()
            .all()
        )
        now_dt = _current_hospital_now()
        today = now_dt.date()
        use_row_lock = bool(lock_slot and db.bind is not None and db.bind.dialect.name != "sqlite")

        # Branch A: Explicit slot_id provided (backward-compatible explicit booking)
        if payload.slot_id is not None:
            slot_stmt = select(AppointmentSlot).where(AppointmentSlot.id == payload.slot_id)
            if use_row_lock:
                slot_stmt = slot_stmt.with_for_update()
            slot = db.execute(slot_stmt).scalar_one_or_none()

            if slot is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Appointment slot not found."
                )

            target_doctor_id = payload.doctor_id or slot.doctor_id
            doctor = db.get(Doctor, target_doctor_id)
            if doctor is None or not doctor.is_active:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Active doctor not found.",
                )

            department = db.get(Department, doctor.department_id)
            if department is None or not department.is_active:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Doctor's department is not active for booking.",
                )

            if payload.department_id is not None or (payload.department_name or "").strip():
                req_dept = _resolve_active_department(
                    db, payload.department_id, payload.department_name
                )
                if doctor.department_id != req_dept.id:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Selected doctor does not belong to the requested department.",
                    )

            if slot.doctor_id != doctor.id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Selected slot does not belong to the chosen doctor.",
                )
            if payload.appointment_date is not None and slot.slot_date != payload.appointment_date:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Selected slot date does not match requested appointment_date.",
                )
            if _is_slot_in_past(slot, now_dt):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot book an appointment in a past time slot.",
                )
            if slot.status != "available":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Selected slot {slot.slot_code} is no longer available (status={slot.status}).",
                )

            existing_active = db.execute(
                select(Appointment.id).where(
                    Appointment.slot_id == slot.id,
                    Appointment.booking_status != "cancelled",
                )
            ).scalar_one_or_none()
            if existing_active is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Selected slot already has an active appointment.",
                )

            return patient, doctor, department, slot, histories, False, None

        # Branch B: Auto-select slot (and least-used doctor on target_date when doctor is omitted)
        if payload.appointment_date is not None and payload.appointment_date < today:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot book an appointment on a past date.",
            )

        if payload.doctor_id is not None:
            doctor = db.get(Doctor, payload.doctor_id)
            if doctor is None or not doctor.is_active:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Active doctor not found.",
                )
            department = db.get(Department, doctor.department_id)
            if department is None or not department.is_active:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Doctor's department is not active for booking.",
                )
            if payload.department_id is not None or (payload.department_name or "").strip():
                req_dept = _resolve_active_department(
                    db, payload.department_id, payload.department_name
                )
                if doctor.department_id != req_dept.id:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Selected doctor does not belong to the requested department.",
                    )
            candidate_doctors = [doctor]
            dept_by_id = {department.id: department}
            scope_label = f"doctor {doctor.full_name}"
        elif payload.department_id is not None or (payload.department_name or "").strip():
            department = _resolve_active_department(
                db, payload.department_id, payload.department_name
            )
            candidate_doctors = list(
                db.execute(
                    select(Doctor).where(
                        Doctor.department_id == department.id,
                        Doctor.is_active.is_(True),
                    )
                )
                .scalars()
                .all()
            )
            dept_by_id = {department.id: department}
            scope_label = f"department {department.name}"
        else:
            active_depts = list(
                db.execute(select(Department).where(Department.is_active.is_(True))).scalars().all()
            )
            dept_by_id = {d.id: d for d in active_depts}
            candidate_doctors = (
                list(
                    db.execute(
                        select(Doctor).where(
                            Doctor.is_active.is_(True),
                            Doctor.department_id.in_(list(dept_by_id.keys())),
                        )
                    )
                    .scalars()
                    .all()
                )
                if dept_by_id
                else []
            )
            scope_label = "all active departments"

        if not candidate_doctors:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No active doctors available in {scope_label}.",
            )

        doc_by_id = {d.id: d for d in candidate_doctors}
        candidate_doc_ids = list(doc_by_id.keys())
        booked_slot_ids_subq = select(Appointment.slot_id).where(
            Appointment.booking_status != "cancelled"
        )

        target_date = payload.appointment_date
        if target_date is None:
            min_date_stmt = select(func.min(AppointmentSlot.slot_date)).where(
                AppointmentSlot.doctor_id.in_(candidate_doc_ids),
                AppointmentSlot.status == "available",
                _not_past_slot_clause(now_dt),
                ~AppointmentSlot.id.in_(booked_slot_ids_subq),
            )
            if payload.preferred_time is not None:
                min_date_stmt = min_date_stmt.where(
                    AppointmentSlot.start_time >= payload.preferred_time
                )
            target_date = db.execute(min_date_stmt).scalar_one_or_none()
            if target_date is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"No available appointment slots found for {scope_label}.",
                )

        avail_stmt = (
            select(AppointmentSlot)
            .where(
                AppointmentSlot.doctor_id.in_(candidate_doc_ids),
                AppointmentSlot.slot_date == target_date,
                AppointmentSlot.status == "available",
                _not_past_slot_clause(now_dt),
                ~AppointmentSlot.id.in_(booked_slot_ids_subq),
            )
            .order_by(AppointmentSlot.start_time.asc(), AppointmentSlot.id.asc())
        )
        if payload.preferred_time is not None:
            avail_stmt = avail_stmt.where(AppointmentSlot.start_time >= payload.preferred_time)
        avail_slots = list(db.execute(avail_stmt).scalars().all())

        if not avail_slots:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No available appointment slots found on {target_date} for {scope_label}.",
            )

        avail_by_doc: dict[int, list[AppointmentSlot]] = {}
        for sl in avail_slots:
            avail_by_doc.setdefault(sl.doctor_id, []).append(sl)

        eligible_doc_ids = list(avail_by_doc.keys())

        booked_slot_rows = db.execute(
            select(AppointmentSlot.doctor_id, func.count(AppointmentSlot.id))
            .where(
                AppointmentSlot.doctor_id.in_(eligible_doc_ids),
                AppointmentSlot.slot_date == target_date,
                AppointmentSlot.status == "booked",
            )
            .group_by(AppointmentSlot.doctor_id)
        ).all()
        booked_slot_counts = {int(did): int(cnt or 0) for did, cnt in booked_slot_rows}

        active_appt_rows = db.execute(
            select(Appointment.doctor_id, func.count(Appointment.id))
            .where(
                Appointment.doctor_id.in_(eligible_doc_ids),
                Appointment.appointment_date == target_date,
                Appointment.booking_status != "cancelled",
            )
            .group_by(Appointment.doctor_id)
        ).all()
        active_appt_counts = {int(did): int(cnt or 0) for did, cnt in active_appt_rows}

        used_count = {
            did: max(booked_slot_counts.get(did, 0), active_appt_counts.get(did, 0))
            for did in eligible_doc_ids
        }

        eligible_doc_ids.sort(
            key=lambda did: (
                used_count[did],
                -len(avail_by_doc[did]),
                avail_by_doc[did][0].start_time,
                did,
            )
        )

        chosen_doc_id = eligible_doc_ids[0]
        doctor = doc_by_id[chosen_doc_id]
        department = dept_by_id[doctor.department_id]
        chosen_slot = avail_by_doc[chosen_doc_id][0]

        if use_row_lock:
            locked_slot = db.execute(
                select(AppointmentSlot)
                .where(AppointmentSlot.id == chosen_slot.id)
                .with_for_update()
            ).scalar_one_or_none()
            if locked_slot is None or locked_slot.status != "available":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Selected slot was just reserved by another request. Please retry.",
                )
            existing_active = db.execute(
                select(Appointment.id).where(
                    Appointment.slot_id == locked_slot.id,
                    Appointment.booking_status != "cancelled",
                )
            ).scalar_one_or_none()
            if existing_active is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Selected slot already has an active appointment.",
                )
            chosen_slot = locked_slot

        if payload.doctor_id is not None:
            assignment_note = (
                f"Auto-selected earliest available slot for {doctor.full_name} on {target_date}."
            )
        else:
            assignment_note = (
                f"Auto-assigned to least-used doctor ({doctor.full_name}, {department.name}) "
                f"on {target_date} ({used_count[chosen_doc_id]} booked appointment(s) on that day)."
            )

        return patient, doctor, department, chosen_slot, histories, True, assignment_note

    @fastapi_app.post(
        "/api/v1/appointments/preview",
        response_model=AppointmentPreviewResponse,
        tags=["4. Appointment Booking & PDF"],
        description=(
            "Preview appointment details before confirmation. Requires a valid patient_id from "
            "POST /api/v1/patients/lookup (existing patient) or POST /api/v1/patients (after "
            "collecting required basic information: full_name, date_of_birth, gender, phone_number, address)."
        ),
    )
    def preview_appointment(
        payload: AppointmentPreviewRequest,
        db: Session = Depends(_get_db),
    ) -> AppointmentPreviewResponse:
        (
            patient,
            doctor,
            department,
            slot,
            histories,
            auto_assigned,
            assignment_note,
        ) = _resolve_booking_entities(
            db,
            payload=payload,
            lock_slot=False,
        )
        _, allergies, meds = _summarize_histories(histories)
        dept_out = _department_to_out(db, department, date.today())
        return AppointmentPreviewResponse(
            patient=_patient_to_out(patient),
            allergy_summary=allergies,
            medication_summary=meds,
            department=dept_out,
            doctor=_doctor_to_summary(doctor, department.name),
            slot_id=slot.id,
            appointment_date=slot.slot_date,
            appointment_time=slot.start_time,
            slot_end_time=slot.end_time,
            slot_duration_minutes=slot.slot_duration_minutes,
            consultation_fee_npr=float(doctor.consultation_fee_npr),
            currency=doctor.currency,
            reason_for_visit=payload.reason_for_visit.strip(),
            booking_channel=payload.booking_channel,
            ready_to_confirm=True,
            auto_assigned=auto_assigned,
            assignment_note=assignment_note,
            confirmation_prompt=(
                f"Please confirm booking for {patient.full_name} with {doctor.full_name} "
                f"({department.name}) on {slot.slot_date} at {slot.start_time.strftime('%H:%M')}."
            ),
        )

    @fastapi_app.post(
        "/api/v1/appointments",
        response_model=AppointmentConfirmationResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["4. Appointment Booking & PDF"],
        description=(
            "Create and confirm an appointment. Requires a valid patient_id from "
            "POST /api/v1/patients/lookup (existing patient) or POST /api/v1/patients (after "
            "collecting required basic information: full_name, date_of_birth, gender, phone_number, address) "
            "and confirmed=true."
        ),
    )
    def create_appointment(
        payload: AppointmentCreateRequest,
        request: Request,
        db: Session = Depends(_get_db),
    ) -> AppointmentConfirmationResponse:
        if not payload.confirmed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Patient confirmation (confirmed=true) is required to finalize booking.",
            )

        (
            patient,
            doctor,
            department,
            slot,
            histories,
            auto_assigned,
            assignment_note,
        ) = _resolve_booking_entities(
            db,
            payload=payload,
            lock_slot=True,
        )

        marker = getattr(request.app.state, "marker", "DEMO_SYNTHETIC_HOSPITAL_OPD")
        appt_code = _next_code(db, Appointment, "appointment_code", "APT", 5)
        now_utc = utc_now_naive()

        # Single atomic transaction updating appointment_slots, patients, appointments, and opd_visits (pending).
        tables_updated: list[str] = ["appointment_slots", "patients", "appointments", "opd_visits"]
        try:
            prior_appt = db.execute(
                select(Appointment.id)
                .where(
                    Appointment.patient_id == patient.id,
                    Appointment.booking_status != "cancelled",
                )
                .limit(1)
            ).scalar_one_or_none()
            prior_visit = db.execute(
                select(OpdVisit.id)
                .where(
                    OpdVisit.patient_id == patient.id,
                    OpdVisit.visit_status.notin_(("cancelled", "no_show")),
                )
                .limit(1)
            ).scalar_one_or_none()
            has_prior_activity = (
                prior_appt is not None
                or prior_visit is not None
                or patient.registration_date < date.today()
            )
            if has_prior_activity and patient.registration_type != "returning":
                patient.registration_type = "returning"
            if not patient.municipality or not patient.location_area:
                muni, area = parse_nepal_location(patient.address)
                patient.municipality = patient.municipality or muni
                patient.location_area = patient.location_area or area

            slot.status = "booked"
            appt = Appointment(
                appointment_code=appt_code,
                patient_id=patient.id,
                doctor_id=doctor.id,
                department_id=department.id,
                slot_id=slot.id,
                appointment_date=slot.slot_date,
                appointment_time=slot.start_time,
                reason_for_visit=payload.reason_for_visit.strip(),
                booking_status="confirmed",
                booking_channel=payload.booking_channel,
                booking_timestamp=now_utc,
                confirmation_status="confirmed",
                data_source=marker,
            )
            db.add(appt)
            db.flush()

            visit_code = _next_code(db, OpdVisit, "visit_code", "VIS", 5)
            visit_type = (
                "follow_up"
                if (has_prior_activity or patient.registration_type == "returning")
                else "new_consultation"
            )
            opd_visit = OpdVisit(
                visit_code=visit_code,
                appointment_id=appt.id,
                patient_id=patient.id,
                doctor_id=doctor.id,
                department_id=department.id,
                visit_date=slot.slot_date,
                scheduled_time=slot.start_time,
                check_in_time=None,
                consultation_start_time=None,
                consultation_end_time=None,
                waiting_time_minutes=None,
                appointment_delay_minutes=None,
                consultation_duration_minutes=None,
                visit_type=visit_type,
                consultation_fee_npr=doctor.consultation_fee_npr,
                currency=doctor.currency,
                visit_status="pending",
                chief_complaint=appt.reason_for_visit,
                recommended_tests_fee_npr=Decimal("0.00"),
                total_visit_revenue_npr=doctor.consultation_fee_npr,
                is_synthetic=True,
                data_source=marker,
            )
            db.add(opd_visit)
            db.commit()
            db.refresh(appt)
            db.refresh(opd_visit)
        except Exception:
            db.rollback()
            raise

        confirmations_dir: Path = request.app.state.confirmations_dir
        pdf_path = _render_confirmation_pdf_for_appointment(
            appt, patient, department, doctor, slot, histories, confirmations_dir
        )
        return _build_confirmation_payload(
            appt,
            patient,
            department,
            doctor,
            slot,
            histories,
            pdf_path,
            date.today(),
            auto_assigned=auto_assigned,
            assignment_note=assignment_note,
            request=request,
            opd_visit=opd_visit,
            tables_updated=tables_updated,
        )

    @fastapi_app.get(
        "/api/v1/appointments",
        response_model=AppointmentLookupResponse,
        tags=["4. Appointment Booking & PDF"],
        description=(
            "Retrieve appointment details by appointment_code or list all upcoming appointments by patient_code. "
            "At least one of appointment_code or patient_code is required. "
            "When appointment_code is provided, returns that specific appointment's details and "
            "direct PDF ticket download link (ticket_download_url). When only patient_code is provided, "
            "returns all upcoming active appointments for that patient, each with its ticket_download_url."
        ),
    )
    def get_appointments(
        request: Request,
        query: Annotated[AppointmentLookupQuery, Query()],
        db: Session = Depends(_get_db),
    ) -> AppointmentLookupResponse:
        cleaned_code = query.appointment_code
        cleaned_patient_code = query.patient_code

        today = date.today()
        confirmations_dir: Path = request.app.state.confirmations_dir

        if cleaned_code:
            appt = db.execute(
                select(Appointment).where(
                    func.upper(Appointment.appointment_code) == cleaned_code.upper()
                )
            ).scalar_one_or_none()
            if appt is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found."
                )
            patient = db.get(Patient, appt.patient_id)
            doctor = db.get(Doctor, appt.doctor_id)
            department = db.get(Department, appt.department_id)
            slot = db.get(AppointmentSlot, appt.slot_id)
            if not (patient and doctor and department and slot):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Related appointment entities missing.",
                )
            if (
                cleaned_patient_code is not None
                and patient.patient_code.upper() != cleaned_patient_code.upper()
            ):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Appointment not found for the specified patient.",
                )
            histories = list(
                db.execute(
                    select(PatientMedicalHistory).where(
                        PatientMedicalHistory.patient_id == patient.id
                    )
                )
                .scalars()
                .all()
            )
            pdf_path = confirmations_dir / f"{appt.appointment_code}.pdf"
            appt_out = _build_confirmation_payload(
                appt,
                patient,
                department,
                doctor,
                slot,
                histories,
                pdf_path,
                today,
                request=request,
            )
            return AppointmentLookupResponse(
                lookup_by="appointment_code",
                total=1,
                appointment=appt_out,
                appointments=[appt_out],
                ticket_download_url=appt_out.ticket_download_url,
                message=(
                    f"Appointment {appt.appointment_code} retrieved for {patient.full_name} "
                    f"with {doctor.full_name} ({department.name}). Download ticket via ticket_download_url."
                ),
            )

        assert cleaned_patient_code is not None
        patient = db.execute(
            select(Patient).where(
                func.upper(Patient.patient_code) == cleaned_patient_code.upper()
            )
        ).scalar_one_or_none()
        if patient is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found."
            )
        histories = list(
            db.execute(
                select(PatientMedicalHistory).where(
                    PatientMedicalHistory.patient_id == patient.id
                )
            )
            .scalars()
            .all()
        )
        rows = db.execute(
            select(Appointment, Doctor, Department, AppointmentSlot)
            .join(Doctor, Appointment.doctor_id == Doctor.id)
            .join(Department, Appointment.department_id == Department.id)
            .join(AppointmentSlot, Appointment.slot_id == AppointmentSlot.id)
            .where(
                Appointment.patient_id == patient.id,
                Appointment.appointment_date >= today,
                Appointment.booking_status.notin_(("cancelled", "completed", "no_show")),
            )
            .order_by(
                Appointment.appointment_date.asc(),
                Appointment.appointment_time.asc(),
                Appointment.id.asc(),
            )
        ).all()
        items = [
            _build_confirmation_payload(
                appt,
                patient,
                dept,
                doc,
                slot,
                histories,
                confirmations_dir / f"{appt.appointment_code}.pdf",
                today,
                request=request,
            )
            for appt, doc, dept, slot in rows
        ]
        msg = (
            f"Found {len(items)} upcoming appointment(s) for {patient.full_name} ({patient.patient_code})."
            if items
            else f"No upcoming active appointments found for {patient.full_name} ({patient.patient_code})."
        )
        return AppointmentLookupResponse(
            lookup_by="patient_code",
            total=len(items),
            appointment=None,
            appointments=items,
            ticket_download_url=None,
            message=msg,
        )

    @fastapi_app.get(
        "/api/v1/appointments/{appointment_code}",
        response_model=AppointmentConfirmationResponse,
        tags=["4. Appointment Booking & PDF"],
    )
    def get_appointment(
        appointment_code: str,
        request: Request,
        db: Session = Depends(_get_db),
    ) -> AppointmentConfirmationResponse:
        appt = db.execute(
            select(Appointment).where(
                func.upper(Appointment.appointment_code) == appointment_code.strip().upper()
            )
        ).scalar_one_or_none()
        if appt is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found."
            )
        patient = db.get(Patient, appt.patient_id)
        doctor = db.get(Doctor, appt.doctor_id)
        department = db.get(Department, appt.department_id)
        slot = db.get(AppointmentSlot, appt.slot_id)
        if not (patient and doctor and department and slot):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Related appointment entities missing.",
            )
        histories = list(
            db.execute(
                select(PatientMedicalHistory).where(
                    PatientMedicalHistory.patient_id == patient.id
                )
            )
            .scalars()
            .all()
        )
        confirmations_dir: Path = request.app.state.confirmations_dir
        pdf_path = confirmations_dir / f"{appt.appointment_code}.pdf"
        return _build_confirmation_payload(
            appt,
            patient,
            department,
            doctor,
            slot,
            histories,
            pdf_path,
            date.today(),
            request=request,
        )

    @fastapi_app.patch(
        "/api/v1/appointments/{appointment_code}",
        response_model=AppointmentConfirmationResponse,
        tags=["4. Appointment Booking & PDF"],
    )
    def update_appointment(
        appointment_code: str,
        payload: AppointmentUpdateRequest,
        request: Request,
        db: Session = Depends(_get_db),
    ) -> AppointmentConfirmationResponse:
        appt = db.execute(
            select(Appointment).where(Appointment.appointment_code == appointment_code.strip())
        ).scalar_one_or_none()
        if appt is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found."
            )
        if appt.booking_status in ("completed", "cancelled", "no_show"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Appointments with status '{appt.booking_status}' cannot be updated.",
            )

        patient = db.get(Patient, appt.patient_id)
        old_slot = db.get(AppointmentSlot, appt.slot_id)
        if patient is None or old_slot is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Related appointment entities missing.",
            )

        needs_reschedule = any(
            [
                payload.slot_id is not None,
                payload.doctor_id is not None,
                payload.department_id is not None,
                bool((payload.department_name or "").strip()),
                payload.appointment_date is not None,
                payload.preferred_time is not None,
            ]
        )

        # Keep existing slot cleanly if caller passes the already-assigned slot_id
        if payload.slot_id is not None and payload.slot_id == appt.slot_id:
            if payload.doctor_id is not None and payload.doctor_id != appt.doctor_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Selected slot does not belong to the chosen doctor.",
                )
            if payload.department_id is not None or (payload.department_name or "").strip():
                req_dept = _resolve_active_department(
                    db, payload.department_id, payload.department_name
                )
                if appt.department_id != req_dept.id:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Selected doctor does not belong to the requested department.",
                    )
            if payload.appointment_date is not None and payload.appointment_date != old_slot.slot_date:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Selected slot date does not match requested appointment_date.",
                )
            needs_reschedule = False

        if needs_reschedule:
            preview_req = AppointmentPreviewRequest(
                patient_id=appt.patient_id,
                doctor_id=payload.doctor_id,
                department_id=payload.department_id,
                department_name=payload.department_name,
                slot_id=payload.slot_id,
                appointment_date=payload.appointment_date,
                preferred_time=payload.preferred_time,
                reason_for_visit=(payload.reason_for_visit or appt.reason_for_visit),
                booking_channel=(payload.booking_channel or appt.booking_channel),  # type: ignore[arg-type]
            )
            (
                patient,
                doctor,
                department,
                slot,
                histories,
                auto_assigned,
                assignment_note,
            ) = _resolve_booking_entities(
                db,
                payload=preview_req,
                lock_slot=True,
            )
            if old_slot.id != slot.id:
                other_active = db.execute(
                    select(Appointment.id).where(
                        Appointment.slot_id == old_slot.id,
                        Appointment.id != appt.id,
                        Appointment.booking_status != "cancelled",
                    )
                ).scalar_one_or_none()
                if other_active is None:
                    old_slot.status = "available"
            slot.status = "booked"
            appt.doctor_id = doctor.id
            appt.department_id = department.id
            appt.slot_id = slot.id
            appt.appointment_date = slot.slot_date
            appt.appointment_time = slot.start_time
        else:
            doctor = db.get(Doctor, appt.doctor_id)
            department = db.get(Department, appt.department_id)
            if doctor is None or department is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Related appointment entities missing.",
                )
            slot = old_slot
            histories = list(
                db.execute(
                    select(PatientMedicalHistory).where(
                        PatientMedicalHistory.patient_id == patient.id
                    )
                )
                .scalars()
                .all()
            )
            auto_assigned = False
            assignment_note = None

        if payload.reason_for_visit is not None:
            appt.reason_for_visit = payload.reason_for_visit.strip()
        if payload.booking_channel is not None:
            appt.booking_channel = payload.booking_channel

        marker = getattr(request.app.state, "marker", "DEMO_SYNTHETIC_HOSPITAL_OPD")
        tables_updated: list[str] = ["appointment_slots", "appointments", "opd_visits"]

        linked_visit = db.execute(
            select(OpdVisit).where(OpdVisit.appointment_id == appt.id)
        ).scalar_one_or_none()
        if linked_visit is None:
            linked_visit = OpdVisit(
                visit_code=_next_code(db, OpdVisit, "visit_code", "VIS", 5),
                appointment_id=appt.id,
                patient_id=patient.id,
                doctor_id=doctor.id,
                department_id=department.id,
                visit_date=appt.appointment_date,
                scheduled_time=appt.appointment_time,
                check_in_time=appt.check_in_time,
                visit_type="follow_up" if patient.registration_type == "returning" else "new_consultation",
                consultation_fee_npr=doctor.consultation_fee_npr,
                currency=doctor.currency,
                visit_status="checked_in" if appt.booking_status == "checked_in" else "pending",
                chief_complaint=appt.reason_for_visit,
                recommended_tests_fee_npr=Decimal("0.00"),
                total_visit_revenue_npr=doctor.consultation_fee_npr,
                is_synthetic=True,
                data_source=marker,
            )
            db.add(linked_visit)
        else:
            linked_visit.doctor_id = doctor.id
            linked_visit.department_id = department.id
            linked_visit.visit_date = appt.appointment_date
            linked_visit.scheduled_time = appt.appointment_time
            linked_visit.consultation_fee_npr = doctor.consultation_fee_npr
            linked_visit.chief_complaint = appt.reason_for_visit
            linked_visit.total_visit_revenue_npr = (
                Decimal(doctor.consultation_fee_npr)
                + Decimal(linked_visit.recommended_tests_fee_npr or 0)
            )

        db.commit()
        db.refresh(appt)
        db.refresh(linked_visit)

        confirmations_dir: Path = request.app.state.confirmations_dir
        pdf_path = _render_confirmation_pdf_for_appointment(
            appt, patient, department, doctor, slot, histories, confirmations_dir
        )
        return _build_confirmation_payload(
            appt,
            patient,
            department,
            doctor,
            slot,
            histories,
            pdf_path,
            date.today(),
            auto_assigned=auto_assigned,
            assignment_note=assignment_note,
            message=(
                f"Appointment {appt.appointment_code} updated with {doctor.full_name} "
                f"({department.name}) on {appt.appointment_date} at {appt.appointment_time}. "
                "Download your updated confirmation PDF via confirmation_pdf_url."
            ),
            request=request,
            opd_visit=linked_visit,
            tables_updated=tables_updated,
        )

    @fastapi_app.get(
        "/api/v1/appointments/{appointment_code}/confirmation.pdf",
        tags=["4. Appointment Booking & PDF"],
    )
    def download_appointment_confirmation_pdf(
        appointment_code: str,
        request: Request,
        db: Session = Depends(_get_db),
    ) -> FileResponse:
        appt = db.execute(
            select(Appointment).where(Appointment.appointment_code == appointment_code.strip())
        ).scalar_one_or_none()
        if appt is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found."
            )
        confirmations_dir: Path = request.app.state.confirmations_dir
        pdf_path = confirmations_dir / f"{appt.appointment_code}.pdf"
        if not pdf_path.is_file():
            patient = db.get(Patient, appt.patient_id)
            doctor = db.get(Doctor, appt.doctor_id)
            department = db.get(Department, appt.department_id)
            slot = db.get(AppointmentSlot, appt.slot_id)
            if not (patient and doctor and department and slot):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Related appointment entities missing.",
                )
            histories = list(
                db.execute(
                    select(PatientMedicalHistory).where(
                        PatientMedicalHistory.patient_id == patient.id
                    )
                )
                .scalars()
                .all()
            )
            pdf_path = _render_confirmation_pdf_for_appointment(
                appt, patient, department, doctor, slot, histories, confirmations_dir
            )
        return FileResponse(
            path=pdf_path,
            media_type="application/pdf",
            filename=f"{appt.appointment_code}.pdf",
        )

    @fastapi_app.post(
        "/api/v1/appointments/{appointment_code}/cancel",
        response_model=AppointmentCancelResponse,
        tags=["4. Appointment Booking & PDF"],
    )
    def cancel_appointment(
        appointment_code: str,
        payload: AppointmentCancelRequest,
        db: Session = Depends(_get_db),
    ) -> AppointmentCancelResponse:
        appt = db.execute(
            select(Appointment).where(Appointment.appointment_code == appointment_code.strip())
        ).scalar_one_or_none()
        if appt is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found."
            )
        if appt.booking_status == "completed":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Completed appointments cannot be cancelled.",
            )
        if appt.booking_status == "cancelled":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Appointment is already cancelled.",
            )

        slot = db.get(AppointmentSlot, appt.slot_id)
        appt.booking_status = "cancelled"
        appt.confirmation_status = "cancelled"
        appt.cancellation_reason = payload.reason.strip()
        tables_updated: list[str] = ["appointments", "appointment_slots"]
        if slot is not None:
            other_active = db.execute(
                select(Appointment.id).where(
                    Appointment.slot_id == slot.id,
                    Appointment.id != appt.id,
                    Appointment.booking_status != "cancelled",
                )
            ).scalar_one_or_none()
            if other_active is None:
                slot.status = "available"

        linked_visit = db.execute(
            select(OpdVisit).where(OpdVisit.appointment_id == appt.id)
        ).scalar_one_or_none()
        if linked_visit is not None and linked_visit.visit_status != "completed":
            linked_visit.visit_status = "cancelled"
            tables_updated.append("opd_visits")

        db.commit()
        return AppointmentCancelResponse(
            appointment_code=appt.appointment_code,
            booking_status=appt.booking_status,
            confirmation_status=appt.confirmation_status,
            cancellation_reason=appt.cancellation_reason or "",
            released_slot_id=appt.slot_id,
            released_slot_status=slot.status if slot else "unknown",
            visit_code=linked_visit.visit_code if linked_visit else None,
            visit_status=linked_visit.visit_status if linked_visit else None,
            tables_updated=tables_updated,
        )

    # ------------------------------------------------------------------
    # Supporting Endpoints: Health Packages & Lab Reports (SID + Password)
    # ------------------------------------------------------------------
    @fastapi_app.get(
        "/api/v1/health-packages",
        response_model=HealthPackageListResponse,
        tags=["5. Health Packages & Lab Reports"],
    )
    def list_health_packages(
        search: Optional[str] = Query(default=None, max_length=100),
        limit: int = Query(default=50, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
        db: Session = Depends(_get_db),
    ) -> HealthPackageListResponse:
        stmt = select(HealthPackage).where(HealthPackage.is_active.is_(True))
        if search and search.strip():
            pat = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    HealthPackage.name.ilike(pat),
                    HealthPackage.description.ilike(pat),
                    HealthPackage.included_tests.ilike(pat),
                )
            )
        total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one() or 0
        rows = list(
            db.execute(stmt.order_by(HealthPackage.price_npr.asc()).limit(limit).offset(offset))
            .scalars()
            .all()
        )
        return HealthPackageListResponse(
            total=int(total),
            items=[
                HealthPackageOut(
                    id=hp.id,
                    package_code=hp.package_code,
                    name=hp.name,
                    description=hp.description,
                    included_tests=hp.included_tests,
                    price_npr=float(hp.price_npr),
                    original_price_npr=(
                        float(hp.original_price_npr) if hp.original_price_npr is not None else None
                    ),
                    savings_npr=float(hp.savings_npr) if hp.savings_npr is not None else None,
                    currency=hp.currency,
                    source_url=hp.source_url,
                )
                for hp in rows
            ],
        )

    @fastapi_app.post(
        "/api/v1/lab-reports/lookup",
        response_model=LabReportOut,
        tags=["5. Health Packages & Lab Reports"],
    )
    def lookup_lab_report(
        payload: LabReportLookupRequest,
        db: Session = Depends(_get_db),
    ) -> LabReportOut:
        row = db.execute(
            select(LabOrder, Patient, Doctor.full_name)
            .join(Patient, LabOrder.patient_id == Patient.id)
            .join(Doctor, LabOrder.doctor_id == Doctor.id)
            .where(LabOrder.sample_id == payload.sample_id.strip())
        ).first()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No laboratory report found for the provided SID (sample_id).",
            )
        lab, patient, doctor_name = row
        stored_pw = lab.report_access_password or ""
        if not stored_pw or not hmac.compare_digest(stored_pw, payload.password.strip()):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid password for the provided SID.",
            )
        return LabReportOut(
            lab_order_code=lab.lab_order_code,
            sample_id=lab.sample_id or "",
            bill_receipt_number=lab.bill_receipt_number,
            patient_code=patient.patient_code,
            patient_name=patient.full_name,
            doctor_name=doctor_name,
            test_name=lab.test_name,
            test_category=lab.test_category,
            order_status=lab.order_status,
            ordered_at=lab.ordered_at,
            result_summary=lab.result_summary,
        )

    # ------------------------------------------------------------------
    # Doctor Consultation, Prescriptions, Visit Confirmation & Storyline
    # ------------------------------------------------------------------
    def _resolve_patient_by_identifier(db: Session, patient_identifier: str) -> Patient:
        cleaned = patient_identifier.strip()
        if not cleaned:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient not found.",
            )
        patient: Optional[Patient] = None
        if cleaned.isdigit():
            patient = db.get(Patient, int(cleaned))
        if patient is None:
            patient = db.execute(
                select(Patient).where(func.upper(Patient.patient_code) == cleaned.upper())
            ).scalar_one_or_none()
        if patient is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Patient '{patient_identifier}' not found.",
            )
        return patient

    def _build_visit_detail_out(
        db: Session,
        visit: OpdVisit,
        appointment: Appointment,
        patient: Patient,
        doctor: Doctor,
        department: Department,
        tables_updated: Optional[list[str]] = None,
    ) -> OpdVisitDetailOut:
        diag_rows = list(
            db.execute(
                select(Diagnosis)
                .where(Diagnosis.visit_id == visit.id)
                .order_by(Diagnosis.id.asc())
            )
            .scalars()
            .all()
        )
        rx_rows = list(
            db.execute(
                select(Prescription)
                .where(Prescription.visit_id == visit.id)
                .order_by(Prescription.id.asc())
            )
            .scalars()
            .all()
        )
        lab_rows = list(
            db.execute(
                select(LabOrder)
                .where(LabOrder.visit_id == visit.id)
                .order_by(LabOrder.id.asc())
            )
            .scalars()
            .all()
        )

        cons_fee = round(float(visit.consultation_fee_npr or 0), 2)
        if visit.recommended_tests_fee_npr is not None:
            tests_fee = round(float(visit.recommended_tests_fee_npr), 2)
        else:
            tests_fee = round(sum(float(lab.test_fee_npr or 0) for lab in lab_rows), 2)
        if visit.total_visit_revenue_npr is not None:
            total_rev = round(float(visit.total_visit_revenue_npr), 2)
        else:
            total_rev = round(cons_fee + tests_fee, 2)

        return OpdVisitDetailOut(
            visit_id=visit.id,
            visit_code=visit.visit_code,
            appointment_id=appointment.id,
            appointment_code=appointment.appointment_code,
            patient_id=patient.id,
            patient_code=patient.patient_code,
            patient_name=patient.full_name,
            patient_registration_type=patient.registration_type,
            doctor_id=doctor.id,
            doctor_name=doctor.full_name,
            department_id=department.id,
            department_name=department.name,
            visit_date=visit.visit_date,
            scheduled_time=visit.scheduled_time,
            visit_type=visit.visit_type,
            visit_status=visit.visit_status,
            chief_complaint=visit.chief_complaint,
            clinical_notes=visit.clinical_notes,
            examination_findings=visit.examination_findings,
            vitals_summary=visit.vitals_summary,
            advice_and_precautions=visit.advice_and_precautions,
            follow_up_date=visit.follow_up_date,
            diagnoses=[
                DiagnosisOut(
                    diagnosis_code=d.diagnosis_code,
                    icd10_code=d.icd10_code,
                    diagnosis_name=d.diagnosis_name,
                    diagnosis_type=d.diagnosis_type,
                    severity=d.severity,
                    notes=d.notes,
                    diagnosed_at=d.diagnosed_at,
                )
                for d in diag_rows
            ],
            prescriptions=[
                PrescriptionOut(
                    prescription_code=rx.prescription_code,
                    medication_name=rx.medication_name,
                    dosage=rx.dosage,
                    frequency=rx.frequency,
                    route=rx.route,
                    timing=rx.timing,
                    duration_days=rx.duration_days,
                    instructions=rx.instructions,
                    prescribed_at=rx.prescribed_at,
                    doctor_name=doctor.full_name,
                    visit_code=visit.visit_code,
                    visit_date=visit.visit_date,
                )
                for rx in rx_rows
            ],
            recommended_tests=[
                RecommendedTestOut(
                    lab_order_code=lab.lab_order_code,
                    sample_id=lab.sample_id,
                    bill_receipt_number=lab.bill_receipt_number,
                    report_access_password=lab.report_access_password,
                    test_name=lab.test_name,
                    test_category=lab.test_category,
                    priority=lab.priority,
                    order_status=lab.order_status,
                    test_fee_npr=round(float(lab.test_fee_npr or 0), 2),
                    currency=lab.currency,
                    ordered_at=lab.ordered_at,
                    result_summary=lab.result_summary,
                )
                for lab in lab_rows
            ],
            revenue=OpdVisitRevenueOut(
                consultation_fee_npr=cons_fee,
                recommended_tests_fee_npr=tests_fee,
                total_visit_revenue_npr=total_rev,
                currency=visit.currency or "NPR",
            ),
            tables_updated=tables_updated or [],
        )

    @fastapi_app.post(
        "/api/v1/appointments/{appointment_code}/confirm-visit",
        response_model=OpdVisitDetailOut,
        status_code=status.HTTP_200_OK,
        tags=["6. Doctor Consultation & Prescriptions"],
        description=(
            "Doctor completes the digital OPD consultation and prescription form for a booked "
            "appointment. Atomically confirms opd_visits & appointments (completed), records "
            "diagnoses, prescriptions, recommended lab tests, patient_medical_histories, and "
            "computes linked consultation + recommended tests revenue."
        ),
    )
    def confirm_opd_visit(
        appointment_code: str,
        payload: OpdVisitConfirmRequest,
        request: Request,
        db: Session = Depends(_get_db),
    ) -> OpdVisitDetailOut:
        appointment = db.execute(
            select(Appointment).where(
                func.upper(Appointment.appointment_code) == appointment_code.strip().upper()
            )
        ).scalar_one_or_none()
        if appointment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Appointment '{appointment_code}' not found.",
            )
        if appointment.booking_status in ("cancelled", "no_show"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot confirm visit for {appointment.booking_status} appointment.",
            )
        if appointment.booking_status == "completed":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This appointment's OPD visit has already been confirmed.",
            )

        patient = db.get(Patient, appointment.patient_id)
        department = db.get(Department, appointment.department_id)
        if patient is None or department is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Linked patient or department not found.",
            )

        target_doctor_id = payload.doctor_id or appointment.doctor_id
        doctor = db.get(Doctor, target_doctor_id)
        if doctor is None or not doctor.is_active:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Active doctor not found.",
            )

        visit = db.execute(
            select(OpdVisit).where(OpdVisit.appointment_id == appointment.id)
        ).scalar_one_or_none()
        if visit is not None and visit.visit_status == "completed":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="OPD visit is already completed.",
            )

        marker = getattr(request.app.state, "marker", "DEMO_SYNTHETIC_HOSPITAL_OPD")
        now = utc_now_naive()
        tables_updated: list[str] = ["appointments", "opd_visits"]

        try:
            if appointment.doctor_id != doctor.id:
                appointment.doctor_id = doctor.id
            appointment.booking_status = "completed"

            scheduled_dt = datetime.combine(appointment.appointment_date, appointment.appointment_time)
            check_in_dt = (visit.check_in_time if visit and visit.check_in_time else now)
            consult_start_dt = (
                visit.consultation_start_time if visit and visit.consultation_start_time else now
            )
            consult_end_dt = consult_start_dt + timedelta(
                minutes=payload.consultation_duration_minutes
            )
            waiting_mins = max(0, int((consult_start_dt - check_in_dt).total_seconds() // 60))
            delay_mins = max(0, int((consult_start_dt - scheduled_dt).total_seconds() // 60))

            if visit is None:
                prior_visit = db.execute(
                    select(OpdVisit.id)
                    .where(
                        OpdVisit.patient_id == patient.id,
                        OpdVisit.visit_status.notin_(("cancelled", "no_show")),
                    )
                    .limit(1)
                ).scalar_one_or_none()
                visit = OpdVisit(
                    visit_code=_next_code(db, OpdVisit, "visit_code", "VIS", 5),
                    appointment_id=appointment.id,
                    patient_id=patient.id,
                    doctor_id=doctor.id,
                    department_id=department.id,
                    visit_date=appointment.appointment_date,
                    scheduled_time=appointment.appointment_time,
                    visit_type=(
                        "follow_up"
                        if prior_visit is not None or patient.registration_type == "returning"
                        else "new_consultation"
                    ),
                    consultation_fee_npr=doctor.consultation_fee_npr,
                    currency="NPR",
                    visit_status="completed",
                    is_synthetic=True,
                    data_source=marker,
                )
                db.add(visit)
                db.flush()

            visit.doctor_id = doctor.id
            visit.visit_status = "completed"
            visit.check_in_time = check_in_dt
            visit.consultation_start_time = consult_start_dt
            visit.consultation_end_time = consult_end_dt
            visit.waiting_time_minutes = waiting_mins
            visit.appointment_delay_minutes = delay_mins
            visit.consultation_duration_minutes = payload.consultation_duration_minutes
            visit.consultation_fee_npr = doctor.consultation_fee_npr
            visit.chief_complaint = (
                (payload.chief_complaint or "").strip()
                or visit.chief_complaint
                or appointment.reason_for_visit
                or "OPD Consultation"
            )
            visit.clinical_notes = (payload.clinical_notes or "").strip() or visit.clinical_notes
            visit.examination_findings = (
                (payload.examination_findings or "").strip() or visit.examination_findings
            )
            visit.vitals_summary = (payload.vitals_summary or "").strip() or visit.vitals_summary
            visit.advice_and_precautions = (
                (payload.advice_and_precautions or "").strip() or visit.advice_and_precautions
            )
            if payload.follow_up_date is not None:
                visit.follow_up_date = payload.follow_up_date

            added_dx_names: list[str] = []
            for dx_in in payload.diagnoses:
                dx = Diagnosis(
                    diagnosis_code=_next_code(db, Diagnosis, "diagnosis_code", "DIA", 5),
                    visit_id=visit.id,
                    patient_id=patient.id,
                    doctor_id=doctor.id,
                    icd10_code=dx_in.icd10_code.strip().upper(),
                    diagnosis_name=dx_in.diagnosis_name.strip(),
                    diagnosis_type=dx_in.diagnosis_type,
                    severity=dx_in.severity,
                    notes=(dx_in.notes or "").strip()
                    or f"Recorded during OPD visit {visit.visit_code}.",
                    diagnosed_at=now,
                    is_synthetic=True,
                    data_source=marker,
                )
                db.add(dx)
                db.flush()
                added_dx_names.append(dx.diagnosis_name)
            if payload.diagnoses:
                tables_updated.append("diagnoses")

            added_med_summaries: list[str] = []
            for rx_in in payload.prescriptions:
                rx = Prescription(
                    prescription_code=_next_code(db, Prescription, "prescription_code", "RX", 5),
                    visit_id=visit.id,
                    patient_id=patient.id,
                    doctor_id=doctor.id,
                    medication_name=rx_in.medication_name.strip(),
                    dosage=rx_in.dosage.strip(),
                    frequency=rx_in.frequency.strip(),
                    route=rx_in.route.strip(),
                    timing=(rx_in.timing or "").strip() or None,
                    duration_days=rx_in.duration_days,
                    instructions=(rx_in.instructions or "").strip()
                    or f"Take {rx_in.dosage.strip()} {rx_in.frequency.strip()} for {rx_in.duration_days} days.",
                    prescribed_at=now,
                    is_synthetic=True,
                    data_source=marker,
                )
                db.add(rx)
                db.flush()
                added_med_summaries.append(f"{rx.medication_name} {rx.dosage} ({rx.frequency})")
            if payload.prescriptions:
                tables_updated.append("prescriptions")

            for test_in in payload.recommended_tests:
                pin_val = int.from_bytes(os.urandom(3), "big") % 900000 + 100000
                lab = LabOrder(
                    lab_order_code=_next_code(db, LabOrder, "lab_order_code", "LAB", 5),
                    visit_id=visit.id,
                    patient_id=patient.id,
                    doctor_id=doctor.id,
                    test_name=test_in.test_name.strip(),
                    test_category=test_in.test_category.strip(),
                    priority=test_in.priority,
                    order_status="ordered",
                    test_fee_npr=Decimal(f"{test_in.test_fee_npr:.2f}"),
                    currency="NPR",
                    ordered_at=now,
                    sample_id=f"SID-{now.year}-{uuid.uuid4().hex[:8].upper()}",
                    report_access_password=f"NMC-{pin_val}",
                    bill_receipt_number=f"BILL-{now.year}-{uuid.uuid4().hex[:8].upper()}",
                    result_summary=(test_in.notes or "").strip() or None,
                    is_synthetic=True,
                    data_source=marker,
                )
                db.add(lab)
                db.flush()
            if payload.recommended_tests:
                tables_updated.append("lab_orders")

            all_visit_tests = list(
                db.execute(select(LabOrder).where(LabOrder.visit_id == visit.id)).scalars().all()
            )
            tests_fee_dec = sum(
                (Decimal(str(t.test_fee_npr or 0)) for t in all_visit_tests),
                Decimal("0.00"),
            )
            cons_fee_dec = Decimal(str(visit.consultation_fee_npr or 0))
            visit.recommended_tests_fee_npr = tests_fee_dec
            visit.total_visit_revenue_npr = cons_fee_dec + tests_fee_dec

            # Update / record clinical summary in patient_medical_histories
            cleaned_allergies = (payload.known_allergies or "").strip()
            meds_text = ", ".join(added_med_summaries)[:250] if added_med_summaries else "None reported"
            primary_dx_name = (
                next(
                    (d.diagnosis_name.strip() for d in payload.diagnoses if d.diagnosis_type == "primary"),
                    added_dx_names[0] if added_dx_names else None,
                )
            )
            if primary_dx_name or added_med_summaries or cleaned_allergies:
                cond_label = (primary_dx_name or visit.chief_complaint or "OPD Follow-up Care")[:120]
                existing_mh = db.execute(
                    select(PatientMedicalHistory).where(
                        PatientMedicalHistory.patient_id == patient.id,
                        func.lower(PatientMedicalHistory.condition_name) == cond_label.lower(),
                    )
                ).scalar_one_or_none()
                if existing_mh is not None:
                    if added_med_summaries:
                        existing_mh.current_medications = meds_text
                    if cleaned_allergies:
                        existing_mh.known_allergies = cleaned_allergies[:250]
                    existing_mh.previous_diagnoses = (
                        f"Confirmed OPD visit {visit.visit_code} ({visit.visit_date.isoformat()})"
                    )
                    existing_mh.previous_consultations = f"{doctor.full_name} ({department.name})"
                    existing_mh.recorded_date = visit.visit_date
                    if visit.clinical_notes:
                        existing_mh.notes = visit.clinical_notes[:500]
                else:
                    mh = PatientMedicalHistory(
                        history_code=_next_code(db, PatientMedicalHistory, "history_code", "HIS", 4),
                        patient_id=patient.id,
                        condition_name=cond_label,
                        condition_status="active",
                        severity=(
                            payload.diagnoses[0].severity if payload.diagnoses else "moderate"
                        ),
                        current_medications=meds_text,
                        known_allergies=cleaned_allergies[:250] if cleaned_allergies else "None known",
                        previous_diagnoses=(
                            f"Confirmed OPD visit {visit.visit_code} ({visit.visit_date.isoformat()})"
                        ),
                        previous_consultations=f"{doctor.full_name} ({department.name})",
                        recorded_date=visit.visit_date,
                        notes=(
                            (visit.clinical_notes or "")[:500]
                            or f"[SYNTHETIC DEMO RECORD] Recorded upon confirming {visit.visit_code}."
                        ),
                        is_synthetic=True,
                        data_source=marker,
                    )
                    db.add(mh)
                    db.flush()
                tables_updated.append("patient_medical_histories")

            db.commit()
            db.refresh(visit)
            db.refresh(appointment)
        except Exception:
            db.rollback()
            raise

        return _build_visit_detail_out(
            db,
            visit,
            appointment,
            patient,
            doctor,
            department,
            tables_updated=tables_updated,
        )

    @fastapi_app.get(
        "/api/v1/opd-visits/{visit_code}",
        response_model=OpdVisitDetailOut,
        tags=["6. Doctor Consultation & Prescriptions"],
        description="View full digital consultation, diagnoses, prescriptions, recommended tests, and revenue for an OPD visit.",
    )
    def get_opd_visit_detail(
        visit_code: str,
        db: Session = Depends(_get_db),
    ) -> OpdVisitDetailOut:
        visit = db.execute(
            select(OpdVisit).where(func.upper(OpdVisit.visit_code) == visit_code.strip().upper())
        ).scalar_one_or_none()
        if visit is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"OPD visit '{visit_code}' not found.",
            )
        appointment = db.get(Appointment, visit.appointment_id)
        patient = db.get(Patient, visit.patient_id)
        doctor = db.get(Doctor, visit.doctor_id)
        department = db.get(Department, visit.department_id)
        if not (appointment and patient and doctor and department):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Linked appointment/patient/doctor/department record not found.",
            )
        return _build_visit_detail_out(db, visit, appointment, patient, doctor, department)

    @fastapi_app.get(
        "/api/v1/patients/{patient_identifier}/clinical-summary",
        response_model=PatientClinicalSummaryResponse,
        tags=["6. Doctor Consultation & Prescriptions"],
        description=(
            "Doctor-facing patient longitudinal clinical summary showing known allergies, active conditions, "
            "current medications, last confirmed visit, and complete OPD visit/prescription history."
        ),
    )
    def get_patient_clinical_summary(
        patient_identifier: str,
        db: Session = Depends(_get_db),
    ) -> PatientClinicalSummaryResponse:
        patient = _resolve_patient_by_identifier(db, patient_identifier)
        histories = list(
            db.execute(
                select(PatientMedicalHistory)
                .where(PatientMedicalHistory.patient_id == patient.id)
                .order_by(PatientMedicalHistory.recorded_date.desc(), PatientMedicalHistory.id.desc())
            )
            .scalars()
            .all()
        )
        _, allergies, meds_from_history = _summarize_histories(histories)

        visit_rows = db.execute(
            select(OpdVisit, Appointment, Doctor, Department)
            .join(Appointment, OpdVisit.appointment_id == Appointment.id)
            .join(Doctor, OpdVisit.doctor_id == Doctor.id)
            .join(Department, OpdVisit.department_id == Department.id)
            .where(OpdVisit.patient_id == patient.id)
            .order_by(OpdVisit.visit_date.desc(), OpdVisit.id.desc())
        ).all()

        visit_details = [
            _build_visit_detail_out(db, visit, appt, patient, doc, dept)
            for visit, appt, doc, dept in visit_rows
        ]
        completed_visits = sum(1 for v in visit_details if v.visit_status == "completed")
        pending_visits = sum(
            1 for v in visit_details if v.visit_status in ("pending", "checked_in")
        )
        last_visit = next((v for v in visit_details if v.visit_status == "completed"), None)

        active_conditions: list[str] = []
        seen_cond: set[str] = set()
        for h in histories:
            if h.condition_status != "resolved":
                name = h.condition_name.strip()
                if name and name.lower() not in seen_cond:
                    seen_cond.add(name.lower())
                    active_conditions.append(name)
        for v in visit_details:
            if v.visit_status == "completed":
                for d in v.diagnoses:
                    name = d.diagnosis_name.strip()
                    if name and name.lower() not in seen_cond:
                        seen_cond.add(name.lower())
                        active_conditions.append(name)

        current_meds: list[str] = []
        seen_med: set[str] = set()
        for v in visit_details:
            if v.visit_status == "completed":
                for rx in v.prescriptions:
                    label = f"{rx.medication_name} {rx.dosage} ({rx.frequency})"
                    if rx.medication_name.lower() not in seen_med:
                        seen_med.add(rx.medication_name.lower())
                        current_meds.append(label)
        for med_item in meds_from_history:
            key = med_item.split()[0].lower() if med_item.split() else med_item.lower()
            if key not in seen_med and med_item.lower() not in seen_med:
                seen_med.add(med_item.lower())
                current_meds.append(med_item)

        summary_parts = [
            f"{patient.full_name} ({patient.patient_code}, {patient.registration_type.upper()} patient): "
            f"{completed_visits} completed and {pending_visits} pending OPD visit(s)."
        ]
        if allergies:
            summary_parts.append(f"Allergies: {', '.join(allergies)}.")
        else:
            summary_parts.append("Allergies: None known.")
        if active_conditions:
            summary_parts.append(f"Conditions: {', '.join(active_conditions[:5])}.")
        if current_meds:
            summary_parts.append(f"Medications: {', '.join(current_meds[:6])}.")
        if last_visit is not None:
            dx_names = [d.diagnosis_name for d in last_visit.diagnoses] or ["OPD Consultation"]
            summary_parts.append(
                f"Last visit {last_visit.visit_code} on {last_visit.visit_date.isoformat()} with "
                f"{last_visit.doctor_name} ({last_visit.department_name}): "
                f"{', '.join(dx_names)}; {len(last_visit.prescriptions)} prescription(s), "
                f"{len(last_visit.recommended_tests)} test(s)."
            )

        return PatientClinicalSummaryResponse(
            patient=_patient_to_out(patient),
            total_visits=len(visit_details),
            completed_visits=completed_visits,
            pending_visits=pending_visits,
            known_allergies=allergies,
            active_conditions=active_conditions,
            current_medications=current_meds,
            last_visit=last_visit,
            visit_history=visit_details,
            summary_text=" ".join(summary_parts),
        )

    @fastapi_app.get(
        "/api/v1/patients/{patient_identifier}/prescriptions",
        response_model=PatientPrescriptionsResponse,
        tags=["6. Doctor Consultation & Prescriptions"],
        description=(
            "Patient-facing endpoint to view confirmed visits, digital prescriptions, clinical "
            "instructions, recommended tests, and billing breakdown."
        ),
    )
    def get_patient_prescriptions(
        patient_identifier: str,
        appointment_code: Optional[str] = Query(default=None),
        visit_status: Optional[str] = Query(default=None),
        db: Session = Depends(_get_db),
    ) -> PatientPrescriptionsResponse:
        patient = _resolve_patient_by_identifier(db, patient_identifier)
        stmt = (
            select(OpdVisit, Appointment, Doctor, Department)
            .join(Appointment, OpdVisit.appointment_id == Appointment.id)
            .join(Doctor, OpdVisit.doctor_id == Doctor.id)
            .join(Department, OpdVisit.department_id == Department.id)
            .where(OpdVisit.patient_id == patient.id)
        )
        if appointment_code:
            stmt = stmt.where(
                func.upper(Appointment.appointment_code) == appointment_code.strip().upper()
            )
        if visit_status:
            stmt = stmt.where(OpdVisit.visit_status == visit_status.strip().lower())

        rows = db.execute(
            stmt.order_by(OpdVisit.visit_date.desc(), OpdVisit.id.desc())
        ).all()
        visits = [
            _build_visit_detail_out(db, visit, appt, patient, doc, dept)
            for visit, appt, doc, dept in rows
        ]
        total_rx = sum(len(v.prescriptions) for v in visits)
        return PatientPrescriptionsResponse(
            patient=_patient_to_out(patient),
            total_visits=len(visits),
            total_prescriptions=total_rx,
            visits=visits,
        )

    # ------------------------------------------------------------------
    # Stakeholder Patient Intelligence Analytics (OPD, Rx, Tests, Revenue)
    # ------------------------------------------------------------------
    @fastapi_app.get(
        "/api/v1/analytics/patient-intelligence",
        response_model=PatientIntelligenceResponse,
        tags=["7. Stakeholder Patient Intelligence"],
        description=(
            "Stakeholder analytics scoped to the OPD booking -> consultation -> prescription -> "
            "recommended tests -> revenue flow: OPD visits, returning patients, diagnoses, "
            "prescriptions, recommended tests, linked revenue, and location-wise distribution."
        ),
    )
    def get_patient_intelligence(
        start_date: Optional[date] = Query(
            default=None, description="Optional range start date (YYYY-MM-DD)."
        ),
        end_date: Optional[date] = Query(
            default=None, description="Optional range end date (YYYY-MM-DD)."
        ),
        month: Optional[str] = Query(
            default=None,
            pattern=r"^\d{4}-\d{2}$",
            description="Optional calendar month filter (YYYY-MM).",
        ),
        scope: Literal["this_month", "date_range", "all_time"] = Query(
            default="this_month",
            description="Default window when start_date/end_date/month are omitted.",
        ),
        department_id: Optional[int] = Query(default=None, ge=1),
        top_n: int = Query(default=10, ge=1, le=50),
        db: Session = Depends(_get_db),
    ) -> PatientIntelligenceResponse:
        today = date.today()
        if start_date is not None or end_date is not None:
            eff_start = start_date or end_date or today
            eff_end = end_date or start_date or today
            if eff_start > eff_end:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="start_date cannot be after end_date.",
                )
            resolved_scope = "date_range"
            range_label = f"{eff_start.isoformat()} to {eff_end.isoformat()}"
        elif month is not None:
            yr, mo = map(int, month.split("-"))
            if not (1 <= mo <= 12):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="month must be in YYYY-MM format with month 01-12.",
                )
            last_day = calendar.monthrange(yr, mo)[1]
            eff_start = date(yr, mo, 1)
            eff_end = date(yr, mo, last_day)
            resolved_scope = "month"
            range_label = f"{eff_start.strftime('%B %Y')}"
        elif scope == "all_time":
            min_opd, max_opd = db.execute(
                select(func.min(OpdVisit.visit_date), func.max(OpdVisit.visit_date))
            ).one()
            eff_start = min_opd or today
            eff_end = max_opd or today
            resolved_scope = "all_time"
            range_label = "All Time"
        else:
            last_day = calendar.monthrange(today.year, today.month)[1]
            eff_start = date(today.year, today.month, 1)
            eff_end = date(today.year, today.month, last_day)
            resolved_scope = "this_month"
            range_label = f"This Month ({eff_start.strftime('%B %Y')})"

        # 1. OPD Visits, Department Breakdown & Linked Revenue
        visit_stmt = (
            select(OpdVisit, Department.name)
            .join(Department, OpdVisit.department_id == Department.id)
            .where(OpdVisit.visit_date >= eff_start, OpdVisit.visit_date <= eff_end)
        )
        if department_id is not None:
            visit_stmt = visit_stmt.where(OpdVisit.department_id == department_id)
        visit_rows = db.execute(visit_stmt).all()

        appt_stmt = select(Appointment).where(
            Appointment.appointment_date >= eff_start,
            Appointment.appointment_date <= eff_end,
            Appointment.booking_status.in_(("cancelled", "no_show")),
        )
        if department_id is not None:
            appt_stmt = appt_stmt.where(Appointment.department_id == department_id)
        inactive_appts = list(db.execute(appt_stmt).scalars().all())

        dept_name_map = {
            did: dname
            for did, dname in db.execute(select(Department.id, Department.name)).all()
        }

        completed_opd = 0
        pending_opd = 0
        checked_in_opd = 0
        cancelled_opd = 0
        no_show_opd = 0
        completed_cons_rev = 0.0
        completed_tests_rev = 0.0
        pending_cons_rev = 0.0
        seen_appt_ids: set[int] = set()
        dept_agg: dict[int, dict[str, Any]] = {}

        def _ensure_dept(did: int, dname: Optional[str] = None) -> dict[str, Any]:
            if did not in dept_agg:
                dept_agg[did] = {
                    "department_id": did,
                    "department_name": dname or dept_name_map.get(did, f"Dept {did}"),
                    "total_visits": 0,
                    "completed_visits": 0,
                    "pending_visits": 0,
                    "cancelled_visits": 0,
                    "completed_consultation_revenue_npr": 0.0,
                    "recommended_tests_revenue_npr": 0.0,
                }
            return dept_agg[did]

        active_opd_visits: list[OpdVisit] = []
        for v, dname in visit_rows:
            seen_appt_ids.add(v.appointment_id)
            d_rec = _ensure_dept(v.department_id, dname)
            cons_fee = float(v.consultation_fee_npr or 0)
            tests_fee = float(v.recommended_tests_fee_npr or 0)
            if v.visit_status == "completed":
                completed_opd += 1
                completed_cons_rev += cons_fee
                completed_tests_rev += tests_fee
                d_rec["total_visits"] += 1
                d_rec["completed_visits"] += 1
                d_rec["completed_consultation_revenue_npr"] += cons_fee
                d_rec["recommended_tests_revenue_npr"] += tests_fee
                active_opd_visits.append(v)
            elif v.visit_status == "pending":
                pending_opd += 1
                pending_cons_rev += cons_fee
                d_rec["total_visits"] += 1
                d_rec["pending_visits"] += 1
                active_opd_visits.append(v)
            elif v.visit_status == "checked_in":
                checked_in_opd += 1
                pending_cons_rev += cons_fee
                d_rec["total_visits"] += 1
                d_rec["pending_visits"] += 1
                active_opd_visits.append(v)
            elif v.visit_status == "cancelled":
                cancelled_opd += 1
                d_rec["cancelled_visits"] += 1
            elif v.visit_status == "no_show":
                no_show_opd += 1

        for ap in inactive_appts:
            if ap.id in seen_appt_ids:
                continue
            d_rec = _ensure_dept(ap.department_id)
            if ap.booking_status == "cancelled":
                cancelled_opd += 1
                d_rec["cancelled_visits"] += 1
            elif ap.booking_status == "no_show":
                no_show_opd += 1

        total_opd = completed_opd + pending_opd + checked_in_opd
        by_department = [
            DepartmentOpdStatsOut(
                department_id=item["department_id"],
                department_name=item["department_name"],
                total_visits=item["total_visits"],
                completed_visits=item["completed_visits"],
                pending_visits=item["pending_visits"],
                cancelled_visits=item["cancelled_visits"],
                completed_consultation_revenue_npr=round(
                    item["completed_consultation_revenue_npr"], 2
                ),
                recommended_tests_revenue_npr=round(
                    item["recommended_tests_revenue_npr"], 2
                ),
                total_revenue_npr=round(
                    item["completed_consultation_revenue_npr"]
                    + item["recommended_tests_revenue_npr"],
                    2,
                ),
            )
            for item in sorted(
                dept_agg.values(),
                key=lambda x: (-x["total_visits"], -x["completed_visits"], x["department_name"]),
            )
        ]

        # 2. Returning Patients in Date Range
        range_visit_count_by_pat: dict[int, int] = defaultdict(int)
        for v in active_opd_visits:
            range_visit_count_by_pat[v.patient_id] += 1

        visited_pat_ids = list(range_visit_count_by_pat.keys())
        patients_in_range: dict[int, Patient] = {}
        prior_opd_ids: set[int] = set()
        if visited_pat_ids:
            patients_in_range = {
                p.id: p
                for p in db.execute(
                    select(Patient).where(Patient.id.in_(visited_pat_ids))
                )
                .scalars()
                .all()
            }
            prior_opd_ids = set(
                db.execute(
                    select(OpdVisit.patient_id)
                    .where(
                        OpdVisit.patient_id.in_(visited_pat_ids),
                        OpdVisit.visit_date < eff_start,
                        OpdVisit.visit_status.notin_(("cancelled", "no_show")),
                    )
                    .distinct()
                )
                .scalars()
                .all()
            )

        returning_count = 0
        new_count = 0
        repeat_visits = 0
        for pid in visited_pat_ids:
            pat = patients_in_range.get(pid)
            cnt_in_range = range_visit_count_by_pat[pid]
            if cnt_in_range > 1:
                repeat_visits += cnt_in_range - 1
            is_ret = (
                (pat is not None and pat.registration_type == "returning")
                or pid in prior_opd_ids
                or cnt_in_range >= 2
            )
            if is_ret:
                returning_count += 1
            else:
                new_count += 1

        unique_visited = len(visited_pat_ids)
        ret_rate = round((returning_count / unique_visited) * 100.0, 2) if unique_visited else 0.0

        # 3. Most Common Disease & Top Diseases (OPD Diagnoses)
        diag_stmt = (
            select(Diagnosis, Department.name)
            .join(OpdVisit, Diagnosis.visit_id == OpdVisit.id)
            .join(Department, OpdVisit.department_id == Department.id)
            .where(
                OpdVisit.visit_date >= eff_start,
                OpdVisit.visit_date <= eff_end,
                OpdVisit.visit_status == "completed",
            )
        )
        if department_id is not None:
            diag_stmt = diag_stmt.where(OpdVisit.department_id == department_id)
        diag_rows = db.execute(diag_stmt).all()

        disease_stats: dict[str, dict[str, Any]] = {}
        for diag, dname in diag_rows:
            cleaned_name = (diag.diagnosis_name or "").strip()
            if not cleaned_name:
                continue
            key = cleaned_name.lower()
            if key not in disease_stats:
                disease_stats[key] = {
                    "disease_name": cleaned_name,
                    "icd10_code": diag.icd10_code,
                    "case_count": 0,
                    "patients": set(),
                    "depts": defaultdict(int),
                }
            rec = disease_stats[key]
            rec["case_count"] += 1
            rec["patients"].add(diag.patient_id)
            rec["depts"][dname] += 1
            if not rec["icd10_code"] and diag.icd10_code:
                rec["icd10_code"] = diag.icd10_code

        total_disease_cases = sum(item["case_count"] for item in disease_stats.values())
        sorted_diseases = sorted(
            disease_stats.values(),
            key=lambda x: (-x["case_count"], -len(x["patients"]), x["disease_name"]),
        )[:top_n]
        top_diseases = [
            DiseaseIntelligenceItemOut(
                disease_name=item["disease_name"],
                icd10_code=item["icd10_code"],
                case_count=item["case_count"],
                unique_patients=len(item["patients"]),
                share_pct=(
                    round((item["case_count"] / total_disease_cases) * 100.0, 2)
                    if total_disease_cases
                    else 0.0
                ),
                top_department=max(item["depts"].items(), key=lambda kv: kv[1])[0],
            )
            for item in sorted_diseases
        ]
        most_common_disease = top_diseases[0] if top_diseases else None

        # 4. Prescription & Recommended Tests Intelligence
        rx_stmt = (
            select(Prescription)
            .join(OpdVisit, Prescription.visit_id == OpdVisit.id)
            .where(
                OpdVisit.visit_date >= eff_start,
                OpdVisit.visit_date <= eff_end,
                OpdVisit.visit_status == "completed",
            )
        )
        if department_id is not None:
            rx_stmt = rx_stmt.where(OpdVisit.department_id == department_id)
        rx_rows = list(db.execute(rx_stmt).scalars().all())

        med_agg: dict[str, dict[str, Any]] = {}
        for rx in rx_rows:
            mname = (rx.medication_name or "").strip()
            if not mname:
                continue
            key = mname.lower()
            if key not in med_agg:
                med_agg[key] = {
                    "medication_name": mname,
                    "count": 0,
                    "patients": set(),
                }
            med_agg[key]["count"] += 1
            med_agg[key]["patients"].add(rx.patient_id)

        top_meds = [
            {
                "medication_name": item["medication_name"],
                "count": item["count"],
                "unique_patients": len(item["patients"]),
            }
            for item in sorted(
                med_agg.values(),
                key=lambda x: (-x["count"], -len(x["patients"]), x["medication_name"]),
            )[:top_n]
        ]

        lab_stmt = (
            select(LabOrder)
            .join(OpdVisit, LabOrder.visit_id == OpdVisit.id)
            .where(
                OpdVisit.visit_date >= eff_start,
                OpdVisit.visit_date <= eff_end,
                OpdVisit.visit_status == "completed",
                LabOrder.order_status != "cancelled",
            )
        )
        if department_id is not None:
            lab_stmt = lab_stmt.where(OpdVisit.department_id == department_id)
        lab_rows = list(db.execute(lab_stmt).scalars().all())

        test_agg: dict[str, dict[str, Any]] = {}
        lab_fee_sum = 0.0
        for lab in lab_rows:
            tname = (lab.test_name or "").strip()
            if not tname:
                continue
            fee_val = float(lab.test_fee_npr or 0)
            lab_fee_sum += fee_val
            key = tname.lower()
            if key not in test_agg:
                test_agg[key] = {
                    "test_name": tname,
                    "test_category": lab.test_category,
                    "count": 0,
                    "total_revenue_npr": 0.0,
                }
            test_agg[key]["count"] += 1
            test_agg[key]["total_revenue_npr"] += fee_val

        top_tests = [
            {
                "test_name": item["test_name"],
                "test_category": item["test_category"],
                "count": item["count"],
                "total_revenue_npr": round(item["total_revenue_npr"], 2),
            }
            for item in sorted(
                test_agg.values(),
                key=lambda x: (-x["count"], -x["total_revenue_npr"], x["test_name"]),
            )[:top_n]
        ]

        # 5. Location-Wise Patient Distribution
        muni_agg: dict[str, dict[str, Any]] = {}
        area_agg: dict[tuple[str, str], dict[str, Any]] = {}

        def _pat_loc(pid: int) -> tuple[str, str]:
            pat = patients_in_range.get(pid)
            if pat is None:
                return "Other / Unspecified", "Unspecified"
            if pat.municipality and pat.location_area:
                return pat.municipality, pat.location_area
            return parse_nepal_location(pat.address)

        for pid in visited_pat_ids:
            muni, area = _pat_loc(pid)
            if muni not in muni_agg:
                muni_agg[muni] = {
                    "municipality": muni,
                    "patients": set(),
                    "opd_visits": 0,
                }
            muni_agg[muni]["patients"].add(pid)
            a_key = (area, muni)
            if a_key not in area_agg:
                area_agg[a_key] = {
                    "location_area": area,
                    "municipality": muni,
                    "patients": set(),
                    "opd_visits": 0,
                }
            area_agg[a_key]["patients"].add(pid)

        for v in active_opd_visits:
            muni, area = _pat_loc(v.patient_id)
            muni_agg[muni]["opd_visits"] += 1
            area_agg[(area, muni)]["opd_visits"] += 1

        by_municipality = [
            LocationMunicipalityStatsOut(
                municipality=item["municipality"],
                unique_patients=len(item["patients"]),
                total_opd_visits=item["opd_visits"],
                share_pct=(
                    round((len(item["patients"]) / unique_visited) * 100.0, 2)
                    if unique_visited
                    else 0.0
                ),
            )
            for item in sorted(
                muni_agg.values(),
                key=lambda x: (-len(x["patients"]), -x["opd_visits"], x["municipality"]),
            )
        ]
        by_area = [
            LocationAreaStatsOut(
                location_area=item["location_area"],
                municipality=item["municipality"],
                unique_patients=len(item["patients"]),
                total_opd_visits=item["opd_visits"],
            )
            for item in sorted(
                area_agg.values(),
                key=lambda x: (-len(x["patients"]), -x["opd_visits"], x["location_area"]),
            )[:top_n]
        ]

        eff_tests_rev = round(completed_tests_rev if completed_tests_rev else lab_fee_sum, 2)
        return PatientIntelligenceResponse(
            date_range=DateRangeOut(
                start_date=eff_start,
                end_date=eff_end,
                scope=resolved_scope,
                label=range_label,
            ),
            opd_visits=OpdVisitIntelligenceOut(
                total_opd_visits=total_opd,
                completed_opd_visits=completed_opd,
                pending_opd_visits=pending_opd,
                checked_in_opd_visits=checked_in_opd,
                cancelled_opd_visits=cancelled_opd,
                no_show_opd_visits=no_show_opd,
                by_department=by_department,
            ),
            revenue=RevenueIntelligenceOut(
                completed_consultation_revenue_npr=round(completed_cons_rev, 2),
                recommended_tests_revenue_npr=eff_tests_rev,
                total_realized_revenue_npr=round(completed_cons_rev + eff_tests_rev, 2),
                projected_pending_consultation_revenue_npr=round(pending_cons_rev, 2),
                total_recommended_tests_ordered=len(lab_rows),
                currency="NPR",
            ),
            returning_patients=ReturningPatientIntelligenceOut(
                total_unique_patients_visited=unique_visited,
                total_returning_patients=returning_count,
                total_new_patients=new_count,
                returning_patient_rate_pct=ret_rate,
                repeat_visits_within_range=repeat_visits,
            ),
            most_common_disease=most_common_disease,
            top_diseases=top_diseases,
            prescription_summary=PrescriptionIntelligenceOut(
                total_prescriptions_issued=len(rx_rows),
                unique_medications_prescribed=len(med_agg),
                top_prescribed_medications=top_meds,
            ),
            recommended_tests_summary=RecommendedTestsIntelligenceOut(
                total_tests_recommended=len(lab_rows),
                total_tests_revenue_npr=round(lab_fee_sum, 2),
                top_recommended_tests=top_tests,
            ),
            location_wise_patients=LocationWiseIntelligenceOut(
                by_municipality=by_municipality,
                by_area=by_area,
                top_location=by_municipality[0].municipality if by_municipality else None,
            ),
        )

    # ------------------------------------------------------------------
    # OPD Visits List (Stakeholder & Doctor Portals)
    # ------------------------------------------------------------------
    @fastapi_app.get(
        "/api/v1/opd-visits",
        response_model=OpdVisitListResponse,
        tags=["6. Doctor Consultation & Prescriptions"],
        description="List OPD visits filtered by doctor, patient, department, status, date range, or search text.",
    )
    def list_opd_visits(
        doctor_id: Optional[int] = Query(default=None, ge=1),
        patient_id: Optional[int] = Query(default=None, ge=1),
        department_id: Optional[int] = Query(default=None, ge=1),
        visit_status: Optional[str] = Query(default=None),
        start_date: Optional[date] = Query(default=None),
        end_date: Optional[date] = Query(default=None),
        search: Optional[str] = Query(default=None),
        limit: int = Query(default=30, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
        db: Session = Depends(_get_db),
    ) -> OpdVisitListResponse:
        if start_date and end_date and start_date > end_date:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="start_date cannot be after end_date.",
            )
        stmt = (
            select(OpdVisit, Appointment, Patient, Doctor, Department)
            .join(Appointment, OpdVisit.appointment_id == Appointment.id)
            .join(Patient, OpdVisit.patient_id == Patient.id)
            .join(Doctor, OpdVisit.doctor_id == Doctor.id)
            .join(Department, OpdVisit.department_id == Department.id)
        )
        if doctor_id is not None:
            stmt = stmt.where(OpdVisit.doctor_id == doctor_id)
        if patient_id is not None:
            stmt = stmt.where(OpdVisit.patient_id == patient_id)
        if department_id is not None:
            stmt = stmt.where(OpdVisit.department_id == department_id)
        if visit_status and visit_status.strip().lower() != "all":
            stmt = stmt.where(OpdVisit.visit_status == visit_status.strip().lower())
        if start_date is not None:
            stmt = stmt.where(OpdVisit.visit_date >= start_date)
        if end_date is not None:
            stmt = stmt.where(OpdVisit.visit_date <= end_date)
        if search and search.strip():
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    OpdVisit.visit_code.ilike(pattern),
                    Appointment.appointment_code.ilike(pattern),
                    Patient.full_name.ilike(pattern),
                    Patient.patient_code.ilike(pattern),
                    Doctor.full_name.ilike(pattern),
                    Department.name.ilike(pattern),
                    OpdVisit.chief_complaint.ilike(pattern),
                )
            )

        total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one() or 0
        rows = db.execute(
            stmt.order_by(OpdVisit.visit_date.desc(), OpdVisit.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
        items = [
            _build_visit_detail_out(db, visit, appt, pat, doc, dept)
            for visit, appt, pat, doc, dept in rows
        ]
        return OpdVisitListResponse(total=int(total), items=items)

    # ------------------------------------------------------------------
    # Users & Authentication (Stakeholder, Doctor, Customer)
    # ------------------------------------------------------------------
    def _user_to_out(db: Session, user: UserAccount) -> UserOut:
        doc: Optional[Doctor] = db.get(Doctor, user.doctor_id) if user.doctor_id else None
        dept: Optional[Department] = (
            db.get(Department, doc.department_id) if doc is not None else None
        )
        pat: Optional[Patient] = db.get(Patient, user.patient_id) if user.patient_id else None
        return UserOut(
            id=user.id,
            user_code=user.user_code,
            name=user.name,
            username=user.username,
            email=user.email,
            user_type=user.user_type,  # type: ignore[arg-type]
            doctor_id=doc.id if doc else None,
            doctor_code=doc.doctor_code if doc else None,
            doctor_name=doc.full_name if doc else None,
            department_id=dept.id if dept else None,
            department_name=dept.name if dept else None,
            patient_id=pat.id if pat else None,
            patient_code=pat.patient_code if pat else None,
            is_active=user.is_active,
        )

    def _get_current_user_from_request(request: Request, db: Session) -> UserAccount:
        auth_header = (request.headers.get("authorization") or "").strip()
        if not auth_header.lower().startswith("bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing or invalid Authorization bearer token.",
            )
        token = auth_header[7:].strip()
        payload = decode_access_token(token)
        if payload is None or not payload.get("sub"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session token is invalid or has expired.",
            )
        user = db.get(UserAccount, int(payload["sub"]))
        if user is None or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account not found or inactive.",
            )
        return user

    @fastapi_app.post(
        "/api/v1/auth/login",
        response_model=AuthResponse,
        tags=["8. Users & Authentication"],
        description="Authenticate a stakeholder, doctor, or customer user via username or email.",
    )
    def login_user(
        payload: AuthLoginRequest,
        db: Session = Depends(_get_db),
    ) -> AuthResponse:
        ident = payload.identifier.strip().lower()
        user = db.execute(
            select(UserAccount).where(
                or_(
                    func.lower(UserAccount.username) == ident,
                    func.lower(UserAccount.email) == ident,
                )
            )
        ).scalar_one_or_none()
        if user is None or not verify_password(payload.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid username/email or password.",
            )
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This user account has been deactivated.",
            )
        if payload.expected_user_type and user.user_type != payload.expected_user_type:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Account '{user.username}' belongs to role '{user.user_type}', "
                    f"not '{payload.expected_user_type}'."
                ),
            )
        token = create_access_token(user.id, user.user_type, user.username)
        return AuthResponse(access_token=token, user=_user_to_out(db, user))

    @fastapi_app.post(
        "/api/v1/auth/register",
        response_model=AuthResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["8. Users & Authentication"],
        description="Register a portal/website user account (links or creates patient record for customer accounts).",
    )
    def register_user(
        payload: AuthRegisterRequest,
        request: Request,
        db: Session = Depends(_get_db),
    ) -> AuthResponse:
        cleaned_username = payload.username.strip().lower()
        cleaned_email = payload.email.strip().lower()
        if "@" not in cleaned_email:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Please enter a valid email address.",
            )
        existing = db.execute(
            select(UserAccount.id).where(
                or_(
                    func.lower(UserAccount.username) == cleaned_username,
                    func.lower(UserAccount.email) == cleaned_email,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this username or email already exists.",
            )

        marker = getattr(request.app.state, "marker", "DEMO_SYNTHETIC_HOSPITAL_OPD")
        linked_patient_id: Optional[int] = None
        try:
            if payload.user_type == "customer":
                matched_pat = db.execute(
                    select(Patient).where(func.lower(Patient.email) == cleaned_email)
                ).scalar_one_or_none()
                if matched_pat is not None:
                    linked_patient_id = matched_pat.id
                elif (
                    payload.phone_number
                    and payload.date_of_birth
                    and payload.gender
                    and payload.address
                ):
                    canonical_phone = _canonicalize_nepal_phone(payload.phone_number.strip())
                    muni, area = parse_nepal_location(payload.address)
                    new_pat = Patient(
                        patient_code=_next_code(db, Patient, "patient_code", "PAT", 4),
                        full_name=payload.name.strip(),
                        date_of_birth=payload.date_of_birth,
                        gender=payload.gender,
                        phone_number=canonical_phone,
                        email=cleaned_email,
                        address=payload.address.strip(),
                        municipality=muni,
                        location_area=area,
                        blood_group="Unknown",
                        registration_date=date.today(),
                        registration_type="new",
                        data_source=marker,
                    )
                    db.add(new_pat)
                    db.flush()
                    linked_patient_id = new_pat.id

            user = UserAccount(
                user_code=_next_code(db, UserAccount, "user_code", "USR", 4),
                name=payload.name.strip(),
                username=cleaned_username,
                email=cleaned_email,
                password_hash=hash_password(payload.password, iterations=100_000),
                user_type=payload.user_type,
                patient_id=linked_patient_id,
                is_active=True,
                data_source=marker,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
        except Exception:
            db.rollback()
            raise

        token = create_access_token(user.id, user.user_type, user.username)
        return AuthResponse(access_token=token, user=_user_to_out(db, user))

    @fastapi_app.get(
        "/api/v1/auth/me",
        response_model=UserOut,
        tags=["8. Users & Authentication"],
        description="Return the currently authenticated user profile from the Bearer token.",
    )
    def get_current_user_profile(
        request: Request,
        db: Session = Depends(_get_db),
    ) -> UserOut:
        user = _get_current_user_from_request(request, db)
        return _user_to_out(db, user)

    @fastapi_app.get(
        "/api/v1/users",
        response_model=UserListResponse,
        tags=["8. Users & Authentication"],
        description="List portal and website users filtered optionally by user_type or search query.",
    )
    def list_users(
        user_type: Optional[UserType] = Query(default=None),
        search: Optional[str] = Query(default=None),
        limit: int = Query(default=20, ge=1, le=100),
        db: Session = Depends(_get_db),
    ) -> UserListResponse:
        stmt = select(UserAccount)
        if user_type is not None:
            stmt = stmt.where(UserAccount.user_type == user_type)
        if search and search.strip():
            pat = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    UserAccount.name.ilike(pat),
                    UserAccount.username.ilike(pat),
                    UserAccount.email.ilike(pat),
                )
            )
        total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one() or 0
        users = list(
            db.execute(stmt.order_by(UserAccount.id.asc()).limit(limit)).scalars().all()
        )
        return UserListResponse(
            total=int(total),
            items=[_user_to_out(db, u) for u in users],
        )

    @fastapi_app.get(
        "/api/v1/doctors/by-username/{username}/today",
        response_model=DoctorTodayDashboardResponse,
        tags=["6. Doctor Consultation & Prescriptions"],
        description=(
            "Given a doctor user's username, return the doctor's profile, today's slots, "
            "and how many patients remain to be attended today along with their queue details."
        ),
    )
    def get_doctor_today_by_username(
        username: str,
        target_date: Optional[date] = Query(default=None),
        include_past_slots: bool = Query(default=False),
        db: Session = Depends(_get_db),
    ) -> DoctorTodayDashboardResponse:
        cleaned_username = username.strip().lower()
        user = db.execute(
            select(UserAccount).where(func.lower(UserAccount.username) == cleaned_username)
        ).scalar_one_or_none()
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User '{username}' not found.",
            )
        if user.user_type != "doctor" or user.doctor_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"User '{user.username}' is not linked to a doctor account.",
            )

        doc_row = db.execute(
            select(Doctor, Department.name)
            .join(Department, Doctor.department_id == Department.id)
            .where(Doctor.id == user.doctor_id)
        ).first()
        if doc_row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Linked doctor record not found.",
            )
        doc, dept_name = doc_row

        now_dt = _current_hospital_now()
        eff_date = target_date or now_dt.date()

        slot_filters = [
            AppointmentSlot.doctor_id == doc.id,
            AppointmentSlot.slot_date == eff_date,
        ]
        if not include_past_slots:
            slot_filters.append(_not_past_slot_clause(now_dt))

        today_slot_rows = list(
            db.execute(
                select(AppointmentSlot)
                .where(*slot_filters)
                .order_by(AppointmentSlot.start_time.asc(), AppointmentSlot.id.asc())
            )
            .scalars()
            .all()
        )
        slot_counts_map: dict[str, int] = defaultdict(int)
        for sl in today_slot_rows:
            slot_counts_map[sl.status] += 1
        today_slots_summary = SlotAvailabilitySummary(
            total_slots=len(today_slot_rows),
            available_slots=slot_counts_map.get("available", 0),
            booked_slots=slot_counts_map.get("booked", 0),
            unavailable_slots=slot_counts_map.get("unavailable", 0),
        )

        appt_rows = db.execute(
            select(Appointment, Patient, OpdVisit)
            .join(Patient, Appointment.patient_id == Patient.id)
            .outerjoin(OpdVisit, OpdVisit.appointment_id == Appointment.id)
            .where(
                Appointment.doctor_id == doc.id,
                Appointment.appointment_date == eff_date,
                Appointment.booking_status != "cancelled",
            )
            .order_by(Appointment.appointment_time.asc(), Appointment.id.asc())
        ).all()

        completed_today = 0
        checked_in_today = 0
        pending_today = 0
        patients_to_attend: list[DoctorTodayPatientOut] = []

        for appt, pat, visit in appt_rows:
            v_status = visit.visit_status if visit is not None else None
            b_status = appt.booking_status
            if v_status == "completed" or b_status == "completed":
                completed_today += 1
                continue
            if v_status == "no_show" or b_status == "no_show":
                continue

            if v_status == "checked_in" or b_status == "checked_in":
                checked_in_today += 1
            else:
                pending_today += 1

            patients_to_attend.append(
                DoctorTodayPatientOut(
                    appointment_code=appt.appointment_code,
                    visit_code=visit.visit_code if visit is not None else None,
                    appointment_time=appt.appointment_time,
                    booking_status=b_status,
                    visit_status=v_status,
                    patient_id=pat.id,
                    patient_code=pat.patient_code,
                    patient_name=pat.full_name,
                    patient_registration_type=pat.registration_type,
                    reason_for_visit=appt.reason_for_visit,
                )
            )

        return DoctorTodayDashboardResponse(
            date=eff_date,
            user=_user_to_out(db, user),
            profile=_build_doctor_detail_out(db, doc, dept_name, now_dt),
            total_patients_to_attend=len(patients_to_attend),
            total_scheduled_patients_today=len(appt_rows),
            pending_patients_today=pending_today,
            checked_in_patients_today=checked_in_today,
            completed_patients_today=completed_today,
            patients_to_attend=patients_to_attend,
            today_slots_summary=today_slots_summary,
            today_slots=[_slot_to_out(sl, doc.full_name, dept_name) for sl in today_slot_rows],
        )

    return fastapi_app


app = create_app()
