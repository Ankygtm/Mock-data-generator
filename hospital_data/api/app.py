"""FastAPI application for the Hospital OPD External Patient Appointment Booking Agent."""

from __future__ import annotations

import hmac
import logging
import os
import re
import uuid
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Any, Iterator, Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy import and_, func, or_, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from hospital_data.api.pdf_confirmation import generate_appointment_confirmation_pdf
from hospital_data.api.schemas import (
    AppointmentCancelRequest,
    AppointmentCancelResponse,
    AppointmentConfirmationResponse,
    AppointmentCreateRequest,
    AppointmentPreviewRequest,
    AppointmentPreviewResponse,
    AppointmentUpdateRequest,
    DepartmentListResponse,
    DepartmentOut,
    DepartmentSlotsResponse,
    DoctorDetailOut,
    DoctorListResponse,
    DoctorScheduleOut,
    DoctorSlotsResponse,
    DoctorSummaryOut,
    HealthCheckResponse,
    HealthPackageListResponse,
    HealthPackageOut,
    LabReportLookupRequest,
    LabReportOut,
    MedicalHistoryOut,
    PatientCreateRequest,
    PatientLookupRequest,
    PatientLookupResponse,
    PatientOut,
    RecommendedDoctorOut,
    SlotAvailabilitySummary,
    SlotOut,
    TriageRequest,
    TriageResponse,
)
from hospital_data.config import BASE_DIR, GeneratorConfig, get_hospital_connection_config
from hospital_data.database import get_hospital_engine, get_session_factory, init_schema
from hospital_data.models import (
    Appointment,
    AppointmentSlot,
    Department,
    Doctor,
    DoctorSchedule,
    HealthPackage,
    LabOrder,
    Patient,
    PatientMedicalHistory,
    SymptomDepartmentMapping,
    utc_now_naive,
)

logger = logging.getLogger(__name__)

DEFAULT_CONFIRMATIONS_DIR = BASE_DIR / "output" / "confirmations"
NON_DIAGNOSTIC_DISCLAIMER = (
    "This department and doctor suggestion is for appointment routing only and is not a "
    "medical diagnosis. A qualified physician will evaluate your symptoms during consultation."
)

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


def _departments_to_out(
    session: Session,
    depts: list[Department],
    ref_date: date,
    target_date: Optional[date] = None,
) -> list[DepartmentOut]:
    """Serialize departments in batch with active doctor and bookable slot counts."""
    if not depts:
        return []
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
    return PatientOut(
        id=pat.id,
        patient_code=pat.patient_code,
        full_name=pat.full_name,
        date_of_birth=pat.date_of_birth,
        gender=pat.gender,
        phone_number=pat.phone_number,
        email=pat.email,
        address=pat.address,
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
) -> AppointmentConfirmationResponse:
    _, allergies, _ = _summarize_histories(histories)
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
        confirmation_pdf_url=f"/api/v1/appointments/{appt.appointment_code}/confirmation.pdf",
        confirmation_pdf_path=str(pdf_path),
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
        allow_methods=["GET", "POST", "OPTIONS"],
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
        today = date.today()
        target_date = payload.preferred_date
        booked_slot_ids_subq = select(Appointment.slot_id).where(
            Appointment.booking_status != "cancelled"
        )
        slot_date_filter = (
            AppointmentSlot.slot_date == target_date
            if target_date
            else AppointmentSlot.slot_date >= today
        )
        avail_doc_dept_rows = db.execute(
            select(AppointmentSlot.doctor_id, AppointmentSlot.department_id)
            .join(Doctor, AppointmentSlot.doctor_id == Doctor.id)
            .join(Department, AppointmentSlot.department_id == Department.id)
            .where(
                Doctor.is_active.is_(True),
                Department.is_active.is_(True),
                AppointmentSlot.status == "available",
                slot_date_filter,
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
            db, bookable_depts, today, target_date=target_date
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
        today = date.today()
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
            items=_departments_to_out(db, rows, today),
        )

    @fastapi_app.get(
        "/api/v1/departments/{department_id}/slots",
        response_model=DepartmentSlotsResponse,
        tags=["2. Departments & Slots"],
    )
    def get_department_slots(
        department_id: int,
        slot_date: Optional[date] = None,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        status_filter: str = Query(default="available", pattern="^(available|booked|unavailable|all)$"),
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
        db: Session = Depends(_get_db),
    ) -> DepartmentSlotsResponse:
        dept = db.get(Department, department_id)
        if dept is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found.")

        today = date.today()
        eff_from = date_from or (None if slot_date else today)

        base_filters = [AppointmentSlot.department_id == department_id]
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
        schedules = list(
            db.execute(
                select(DoctorSchedule)
                .where(DoctorSchedule.doctor_id == doctor_id)
                .order_by(DoctorSchedule.day_of_week.asc(), DoctorSchedule.opd_start_time.asc())
            )
            .scalars()
            .all()
        )
        today = date.today()
        slot_counts = dict(
            db.execute(
                select(AppointmentSlot.status, func.count(AppointmentSlot.id))
                .where(AppointmentSlot.doctor_id == doctor_id, AppointmentSlot.slot_date >= today)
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

        today = date.today()
        eff_from = date_from or (None if slot_date else today)

        base_filters = [AppointmentSlot.doctor_id == doctor_id]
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
    )
    def lookup_patient(
        payload: PatientLookupRequest,
        db: Session = Depends(_get_db),
    ) -> PatientLookupResponse:
        target_raw = payload.phone_number.strip()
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
        patient: Optional[Patient] = None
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
        )

    @fastapi_app.post(
        "/api/v1/patients",
        response_model=PatientLookupResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["3. Patients & Medical History"],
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
        patient = Patient(
            patient_code=patient_code,
            full_name=payload.full_name.strip(),
            date_of_birth=payload.date_of_birth,
            gender=payload.gender,
            phone_number=canonical_phone,
            email=email,
            address=payload.address.strip(),
            blood_group=payload.blood_group,
            registration_date=today,
            registration_type="new",
            data_source=marker,
        )
        db.add(patient)
        db.flush()

        histories_to_insert: list[PatientMedicalHistory] = []
        history_entries = list(payload.medical_histories)

        # Merge convenience condition/allergy/medication fields if provided
        if not history_entries and (
            payload.existing_conditions
            or (payload.known_allergies and payload.known_allergies.strip())
            or (payload.current_medications and payload.current_medications.strip())
        ):
            cond_names = payload.existing_conditions or ["Intake Allergy & Medication Baseline"]
            for cond in cond_names:
                history_entries.append(
                    {
                        "condition_name": cond.strip(),
                        "condition_status": "active",
                        "severity": "mild",
                        "current_medications": (payload.current_medications or "None reported").strip(),
                        "known_allergies": (payload.known_allergies or "None known").strip(),
                        "previous_diagnoses": "Reported during new patient registration",
                        "previous_consultations": "Initial intake",
                        "recorded_date": today,
                        "notes": payload.medical_history_notes,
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
                current_medications=entry["current_medications"],
                known_allergies=entry["known_allergies"],
                previous_diagnoses=entry["previous_diagnoses"],
                previous_consultations=entry["previous_consultations"],
                recorded_date=entry["recorded_date"] or today,
                notes=(
                    entry["notes"]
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
        today = date.today()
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
            if slot.slot_date < today:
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
                AppointmentSlot.slot_date >= today,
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
        db.commit()
        db.refresh(appt)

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
            select(Appointment).where(Appointment.appointment_code == appointment_code.strip())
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
            appt, patient, department, doctor, slot, histories, pdf_path, date.today()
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

        db.commit()
        db.refresh(appt)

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
        db.commit()
        return AppointmentCancelResponse(
            appointment_code=appt.appointment_code,
            booking_status=appt.booking_status,
            confirmation_status=appt.confirmation_status,
            cancellation_reason=appt.cancellation_reason or "",
            released_slot_id=appt.slot_id,
            released_slot_status=slot.status if slot else "unknown",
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

    return fastapi_app


app = create_app()
