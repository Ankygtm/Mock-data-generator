"""Pydantic v2 request and response schemas for the Hospital OPD FastAPI service."""

from __future__ import annotations

import re
from datetime import date, datetime, time
from typing import Any, Literal, Optional

from pydantic import AliasChoices, BaseModel, Field, field_validator, model_validator

_PLACEHOLDER_TEXT_VALUES: frozenset[str] = frozenset(
    {
        "n/a",
        "na",
        "none",
        "null",
        "nil",
        "unknown",
        "not provided",
        "not specified",
        "not available",
        "tbd",
        "pending",
        "placeholder",
        "default",
        "anonymous",
        "guest",
        "patient",
        "new patient",
        "user",
        "test",
        "test user",
        "test patient",
        "self",
        "string",
        "-",
        "--",
        "---",
    }
)


class HealthCheckResponse(BaseModel):
    status: Literal["ok"]
    database: str
    connection: str


# ---------------------------------------------------------------------------
# Departments & Doctors
# ---------------------------------------------------------------------------


class DepartmentOut(BaseModel):
    id: int
    department_code: str
    name: str
    description: str
    is_active: bool
    active_doctor_count: int = 0
    available_future_slots: int = 0


class DepartmentListResponse(BaseModel):
    total: int
    items: list[DepartmentOut]


class DoctorSummaryOut(BaseModel):
    id: int
    doctor_code: str
    full_name: str
    department_id: int
    department_name: str
    designation: Optional[str] = None
    specialization: str
    qualification: str
    years_of_experience: int
    consultation_fee_npr: float
    currency: str
    is_active: bool
    languages_spoken: Optional[str] = None


class DoctorScheduleOut(BaseModel):
    id: int
    day_of_week: int
    day_name: str
    session_type: str
    opd_start_time: time
    opd_end_time: time
    slot_duration_minutes: int
    is_working_day: bool
    is_reduced_hours: bool


class DoctorDetailOut(DoctorSummaryOut):
    profile_url: Optional[str] = None
    biography: Optional[str] = None
    clinical_interests: Optional[str] = None
    schedules: list[DoctorScheduleOut] = Field(default_factory=list)
    available_future_slots: int = 0
    booked_future_slots: int = 0


class DoctorListResponse(BaseModel):
    total: int
    items: list[DoctorSummaryOut]


# ---------------------------------------------------------------------------
# Slots (Step 3)
# ---------------------------------------------------------------------------


class SlotOut(BaseModel):
    id: int
    slot_code: str
    doctor_id: int
    doctor_name: str
    department_id: int
    department_name: str
    slot_date: date
    start_time: time
    end_time: time
    session_type: str
    slot_duration_minutes: int
    status: Literal["available", "booked", "unavailable"]


class SlotAvailabilitySummary(BaseModel):
    total_slots: int
    available_slots: int
    booked_slots: int
    unavailable_slots: int


class DoctorSlotsResponse(BaseModel):
    doctor: DoctorSummaryOut
    summary: SlotAvailabilitySummary
    slots: list[SlotOut]


class DepartmentSlotsResponse(BaseModel):
    department: DepartmentOut
    summary: SlotAvailabilitySummary
    slots: list[SlotOut]


# ---------------------------------------------------------------------------
# Symptom Triage & Doctor Recommendation (Steps 1 & 2)
# ---------------------------------------------------------------------------


class TriageRequest(BaseModel):
    symptoms: Optional[str] = Field(default=None, max_length=1000)
    department_name: Optional[str] = Field(default=None, max_length=100)
    doctor_name: Optional[str] = Field(default=None, max_length=120)
    preferred_date: Optional[date] = None
    limit_doctors: int = Field(default=5, ge=1, le=20)

    @model_validator(mode="after")
    def _at_least_one_input(self) -> TriageRequest:
        has_any = any(
            v is not None and v.strip() != ""
            for v in (self.symptoms, self.department_name, self.doctor_name)
        )
        if not has_any:
            raise ValueError(
                "Provide at least one of 'symptoms', 'department_name', or 'doctor_name'."
            )
        return self


class RecommendedDoctorOut(BaseModel):
    doctor: DoctorSummaryOut
    next_available_slot: Optional[SlotOut] = None
    upcoming_available_count: int = 0


class TriageResponse(BaseModel):
    matched_by: Literal["doctor_preference", "department_preference", "symptom_triage"]
    disclaimer: str
    recommended_department: Optional[DepartmentOut] = None
    recommended_departments: list[DepartmentOut] = Field(
        default_factory=list,
        description="Ranked list of matched/recommended departments that currently have available slots.",
    )
    available_departments: list[DepartmentOut] = Field(
        default_factory=list,
        description="All active departments with available slots for the requested timeframe so the user can choose.",
    )
    matched_symptoms: list[str] = Field(default_factory=list)
    recommended_doctors: list[RecommendedDoctorOut] = Field(default_factory=list)
    message: str


# ---------------------------------------------------------------------------
# Patients & Medical History (Step 4)
# ---------------------------------------------------------------------------


class MedicalHistoryIn(BaseModel):
    condition_name: str = Field(..., min_length=1, max_length=120)
    condition_status: Literal["active", "resolved", "under_monitoring"] = "active"
    severity: Literal["mild", "moderate", "severe"] = "mild"
    current_medications: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Optional (not required): current medications.",
    )
    known_allergies: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Optional (not required): known allergies.",
    )
    previous_diagnoses: str = Field(default="Reported by patient during intake", max_length=500)
    previous_consultations: str = Field(default="Initial intake history", max_length=500)
    recorded_date: Optional[date] = None
    notes: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Optional (not required): additional medical history notes.",
    )


class MedicalHistoryOut(BaseModel):
    id: int
    history_code: str
    condition_name: str
    condition_status: str
    severity: str
    current_medications: str
    known_allergies: str
    previous_diagnoses: str
    previous_consultations: str
    recorded_date: date
    notes: str


class PatientLookupRequest(BaseModel):
    patient_code: Optional[str] = Field(
        default=None,
        max_length=32,
        description=(
            "Optional patient code (e.g., PAT-0001). Provide either patient_code OR both "
            "phone_number and date_of_birth."
        ),
    )
    phone_number: Optional[str] = Field(
        default=None,
        max_length=30,
        description=(
            "Patient contact phone number (required together with date_of_birth when "
            "patient_code is omitted)."
        ),
    )
    date_of_birth: Optional[date] = Field(
        default=None,
        validation_alias=AliasChoices("date_of_birth", "dob"),
        description=(
            "Patient date of birth (YYYY-MM-DD, accepts 'date_of_birth' or 'dob'). "
            "Required together with phone_number when patient_code is omitted."
        ),
    )

    @model_validator(mode="after")
    def _validate_lookup_fields(self) -> PatientLookupRequest:
        self.patient_code = self.patient_code.strip() if self.patient_code and self.patient_code.strip() else None
        self.phone_number = self.phone_number.strip() if self.phone_number and self.phone_number.strip() else None

        if self.patient_code is not None:
            if len(self.patient_code) < 2:
                raise ValueError("patient_code must be at least 2 characters.")
            return self

        if self.phone_number is not None and self.date_of_birth is not None:
            if len(self.phone_number) < 6:
                raise ValueError("phone_number must be at least 6 characters.")
            return self

        raise ValueError(
            "Provide either patient_code, or both phone_number and date_of_birth."
        )


class PatientCreateRequest(BaseModel):
    full_name: str = Field(
        ...,
        min_length=2,
        max_length=120,
        description="REQUIRED basic information: patient's real full name collected directly from the patient. Blank or placeholder values are rejected.",
    )
    date_of_birth: date = Field(
        ...,
        validation_alias=AliasChoices("date_of_birth", "dob"),
        description="REQUIRED basic information: patient's date of birth (YYYY-MM-DD, accepts 'date_of_birth' or 'dob').",
    )
    gender: Literal["Male", "Female", "Other"] = Field(
        ...,
        description="REQUIRED basic information: patient's gender ('Male', 'Female', or 'Other').",
    )
    phone_number: str = Field(
        ...,
        min_length=6,
        max_length=30,
        description="REQUIRED basic information: patient's contact phone number collected directly from the patient.",
    )
    email: Optional[str] = Field(
        default=None,
        max_length=150,
        description="Optional email address.",
    )
    address: str = Field(
        ...,
        min_length=3,
        max_length=255,
        description="REQUIRED basic information: patient's residential address collected directly from the patient. Blank or placeholder values are rejected.",
    )
    blood_group: Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-", "Unknown"] = Field(
        default="Unknown",
        description="Optional blood group (defaults to 'Unknown').",
    )
    medical_histories: list[MedicalHistoryIn] = Field(
        default_factory=list,
        max_length=20,
        description="Optional structured medical history entries.",
    )
    existing_conditions: list[str] = Field(
        default_factory=list,
        max_length=20,
        description="Optional list of existing medical condition names.",
    )
    known_allergies: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Optional (not required): known allergies summary. Omit or pass null/empty if not provided.",
    )
    current_medications: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Optional (not required): current medications summary. Omit or pass null/empty if not provided.",
    )
    medical_history_notes: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Optional (not required): intake medical history notes. Omit or pass null/empty if not provided.",
    )

    @field_validator("gender", mode="before")
    @classmethod
    def _normalize_gender(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.lower() in ("male", "female", "other"):
                return stripped.title()
            return stripped
        return value

    @model_validator(mode="after")
    def _validate_required_basic_info(self) -> PatientCreateRequest:
        cleaned_name = " ".join(self.full_name.strip().split())
        if (
            len(cleaned_name) < 2
            or not any(ch.isalpha() for ch in cleaned_name)
            or cleaned_name.lower() in _PLACEHOLDER_TEXT_VALUES
        ):
            raise ValueError(
                "full_name is required basic information; provide the patient's real name."
            )
        self.full_name = cleaned_name

        cleaned_addr = " ".join(self.address.strip().split())
        if (
            len(cleaned_addr) < 3
            or not any(ch.isalnum() for ch in cleaned_addr)
            or cleaned_addr.lower() in _PLACEHOLDER_TEXT_VALUES
            or cleaned_addr.lower() == "address"
        ):
            raise ValueError(
                "address is required basic information; provide the patient's residential address."
            )
        self.address = cleaned_addr

        cleaned_phone = self.phone_number.strip()
        if not cleaned_phone or cleaned_phone.lower() in _PLACEHOLDER_TEXT_VALUES:
            raise ValueError(
                "phone_number is required basic information; provide a valid contact phone number."
            )
        digits = re.sub(r"\D+", "", cleaned_phone)
        if not (7 <= len(digits) <= 15) or len(set(digits)) == 1:
            raise ValueError(
                "phone_number must contain 7 to 15 valid digits and cannot be a repeated-digit placeholder."
            )
        self.phone_number = cleaned_phone

        if self.date_of_birth > date.today():
            raise ValueError("date_of_birth cannot be in the future.")

        if self.email is not None:
            cleaned_email = self.email.strip()
            if not cleaned_email or cleaned_email.lower() in _PLACEHOLDER_TEXT_VALUES:
                self.email = None
            elif not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", cleaned_email):
                raise ValueError("email must be a valid email address when provided.")
            else:
                self.email = cleaned_email

        for opt_attr in ("known_allergies", "current_medications", "medical_history_notes"):
            val = getattr(self, opt_attr)
            if isinstance(val, str):
                stripped_val = val.strip()
                setattr(self, opt_attr, stripped_val or None)

        return self


class PatientOut(BaseModel):
    id: int
    patient_code: str
    full_name: str
    date_of_birth: date
    gender: str
    phone_number: str
    email: Optional[str] = None
    address: str
    municipality: Optional[str] = None
    location_area: Optional[str] = None
    blood_group: str
    registration_date: date
    registration_type: str


class PatientLookupResponse(BaseModel):
    exists: bool
    patient: Optional[PatientOut] = None
    medical_histories: list[MedicalHistoryOut] = Field(default_factory=list)
    allergy_summary: list[str] = Field(default_factory=list)
    medication_summary: list[str] = Field(default_factory=list)
    next_action: Literal["use_existing_patient", "register_new_patient"]
    required_registration_fields: list[str] = Field(
        default_factory=list,
        description="Required basic information fields that must be asked from the patient before calling POST /api/v1/patients when exists is false.",
    )
    optional_registration_fields: list[str] = Field(
        default_factory=list,
        description="Optional registration fields that may be collected when exists is false.",
    )
    message: Optional[str] = Field(
        default=None,
        description="Actionable guidance for the caller or booking agent.",
    )


# ---------------------------------------------------------------------------
# Appointment Review, Booking & Confirmation PDF (Steps 5 & 6)
# ---------------------------------------------------------------------------


class AppointmentPreviewRequest(BaseModel):
    patient_id: int = Field(..., ge=1)
    doctor_id: Optional[int] = Field(default=None, ge=1)
    department_id: Optional[int] = Field(default=None, ge=1)
    department_name: Optional[str] = Field(default=None, max_length=120)
    slot_id: Optional[int] = Field(default=None, ge=1)
    appointment_date: Optional[date] = Field(
        default=None,
        description="Target appointment date when slot_id is omitted (defaults to earliest available date >= today).",
    )
    preferred_time: Optional[time] = Field(
        default=None,
        description="Optional minimum slot start time when auto-selecting an available slot.",
    )
    reason_for_visit: str = Field(..., min_length=2, max_length=255)
    booking_channel: Literal[
        "website", "mobile_app", "call_center", "walk_in", "ai_booking_agent"
    ] = "ai_booking_agent"


class AppointmentPreviewResponse(BaseModel):
    patient: PatientOut
    allergy_summary: list[str] = Field(default_factory=list)
    medication_summary: list[str] = Field(default_factory=list)
    department: DepartmentOut
    doctor: DoctorSummaryOut
    slot_id: int
    appointment_date: date
    appointment_time: time
    slot_end_time: time
    slot_duration_minutes: int
    consultation_fee_npr: float
    currency: str = "NPR"
    reason_for_visit: str
    booking_channel: str
    ready_to_confirm: bool = True
    auto_assigned: bool = False
    assignment_note: Optional[str] = None
    confirmation_prompt: str


class AppointmentCreateRequest(AppointmentPreviewRequest):
    confirmed: bool = True


class AppointmentUpdateRequest(BaseModel):
    doctor_id: Optional[int] = Field(default=None, ge=1)
    department_id: Optional[int] = Field(default=None, ge=1)
    department_name: Optional[str] = Field(default=None, max_length=120)
    slot_id: Optional[int] = Field(default=None, ge=1)
    appointment_date: Optional[date] = Field(
        default=None,
        description="New appointment date when rescheduling without an explicit slot_id.",
    )
    preferred_time: Optional[time] = Field(
        default=None,
        description="Optional minimum slot start time when auto-selecting a new slot.",
    )
    reason_for_visit: Optional[str] = Field(default=None, min_length=2, max_length=255)
    booking_channel: Optional[
        Literal["website", "mobile_app", "call_center", "walk_in", "ai_booking_agent"]
    ] = None

    @model_validator(mode="after")
    def _require_at_least_one_field(self) -> AppointmentUpdateRequest:
        has_any = any(
            [
                self.doctor_id is not None,
                self.department_id is not None,
                self.department_name is not None and self.department_name.strip() != "",
                self.slot_id is not None,
                self.appointment_date is not None,
                self.preferred_time is not None,
                self.reason_for_visit is not None,
                self.booking_channel is not None,
            ]
        )
        if not has_any:
            raise ValueError(
                "Provide at least one field to update (slot_id, doctor_id, department_id, "
                "department_name, appointment_date, preferred_time, reason_for_visit, or booking_channel)."
            )
        return self


class AppointmentConfirmationResponse(BaseModel):
    appointment_id: int
    appointment_code: str
    booking_status: str
    confirmation_status: str
    booking_channel: str
    booking_timestamp: datetime
    patient: PatientOut
    department: DepartmentOut
    doctor: DoctorSummaryOut
    slot_id: int
    appointment_date: date
    appointment_time: time
    slot_end_time: time
    slot_duration_minutes: int
    consultation_fee_npr: float
    currency: str = "NPR"
    reason_for_visit: str
    auto_assigned: bool = False
    assignment_note: Optional[str] = None
    confirmation_pdf_url: str
    ticket_download_url: str = Field(
        ...,
        description="Direct downloadable PDF ticket link for this appointment.",
    )
    confirmation_pdf_path: str
    visit_code: Optional[str] = None
    visit_status: Optional[str] = None
    tables_updated: list[str] = Field(default_factory=list)
    message: str


class AppointmentLookupQuery(BaseModel):
    appointment_code: Optional[str] = Field(
        default=None,
        max_length=40,
        description=(
            "Appointment code (e.g., APT-00001) to retrieve a single appointment's details "
            "and ticket_download_url. At least one of 'appointment_code' or 'patient_code' is required."
        ),
    )
    patient_code: Optional[str] = Field(
        default=None,
        max_length=32,
        description=(
            "Patient code (e.g., PAT-0001) to list all upcoming active appointments for that patient with "
            "ticket_download_url. At least one of 'appointment_code' or 'patient_code' is required."
        ),
    )

    @model_validator(mode="after")
    def _require_code_or_patient_code(self) -> AppointmentLookupQuery:
        cleaned_code = (self.appointment_code or "").strip()
        cleaned_patient_code = (self.patient_code or "").strip()
        self.appointment_code = cleaned_code or None
        self.patient_code = cleaned_patient_code or None
        if self.appointment_code is None and self.patient_code is None:
            raise ValueError(
                "At least one of 'appointment_code' or 'patient_code' is required."
            )
        return self


class AppointmentLookupResponse(BaseModel):
    lookup_by: Literal["appointment_code", "patient_code"]
    total: int
    appointment: Optional[AppointmentConfirmationResponse] = None
    appointments: list[AppointmentConfirmationResponse] = Field(default_factory=list)
    ticket_download_url: Optional[str] = Field(
        default=None,
        description="Direct PDF ticket download link when looked up by appointment_code.",
    )
    message: str


class AppointmentCancelRequest(BaseModel):
    reason: str = Field(..., min_length=2, max_length=255)


class AppointmentCancelResponse(BaseModel):
    appointment_code: str
    booking_status: str
    confirmation_status: str
    cancellation_reason: str
    released_slot_id: int
    released_slot_status: str
    visit_code: Optional[str] = None
    visit_status: Optional[str] = None
    tables_updated: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Health Packages & Online Lab Report Lookup
# ---------------------------------------------------------------------------


class HealthPackageOut(BaseModel):
    id: int
    package_code: str
    name: str
    description: str
    included_tests: Optional[str] = None
    price_npr: float
    original_price_npr: Optional[float] = None
    savings_npr: Optional[float] = None
    currency: str = "NPR"
    source_url: Optional[str] = None


class HealthPackageListResponse(BaseModel):
    total: int
    items: list[HealthPackageOut]


class LabReportLookupRequest(BaseModel):
    sample_id: str = Field(..., min_length=3, max_length=32)
    password: str = Field(..., min_length=3, max_length=64)


class LabReportOut(BaseModel):
    lab_order_code: str
    sample_id: str
    bill_receipt_number: Optional[str] = None
    patient_code: str
    patient_name: str
    doctor_name: str
    test_name: str
    test_category: str
    order_status: str
    ordered_at: datetime
    result_summary: Optional[str] = None


# ---------------------------------------------------------------------------
# Doctor Digital Consultation, Prescriptions, Tests & Revenue
# ---------------------------------------------------------------------------


class DiagnosisIn(BaseModel):
    diagnosis_name: str = Field(..., min_length=2, max_length=150)
    icd10_code: str = Field(default="R69", min_length=2, max_length=20)
    diagnosis_type: Literal["primary", "secondary"] = "primary"
    severity: Literal["mild", "moderate", "severe"] = "moderate"
    notes: Optional[str] = Field(default=None, max_length=500)


class PrescriptionIn(BaseModel):
    medication_name: str = Field(..., min_length=2, max_length=150)
    dosage: str = Field(..., min_length=1, max_length=60)
    frequency: str = Field(..., min_length=1, max_length=60)
    route: str = Field(default="Oral", min_length=1, max_length=40)
    timing: Optional[str] = Field(default=None, max_length=80)
    duration_days: int = Field(..., ge=1, le=365)
    instructions: Optional[str] = Field(default=None, max_length=500)


class RecommendedTestIn(BaseModel):
    test_name: str = Field(..., min_length=2, max_length=150)
    test_category: str = Field(default="General Diagnostics", min_length=2, max_length=60)
    priority: Literal["routine", "urgent"] = "routine"
    test_fee_npr: float = Field(default=500.0, gt=0)
    notes: Optional[str] = Field(default=None, max_length=500)


class OpdVisitConfirmRequest(BaseModel):
    doctor_id: Optional[int] = Field(default=None, ge=1)
    chief_complaint: Optional[str] = Field(default=None, max_length=500)
    clinical_notes: Optional[str] = Field(default=None, max_length=2000)
    examination_findings: Optional[str] = Field(default=None, max_length=2000)
    vitals_summary: Optional[str] = Field(default=None, max_length=500)
    advice_and_precautions: Optional[str] = Field(default=None, max_length=2000)
    follow_up_date: Optional[date] = None
    known_allergies: Optional[str] = Field(default=None, max_length=500)
    diagnoses: list[DiagnosisIn] = Field(default_factory=list, max_length=15)
    prescriptions: list[PrescriptionIn] = Field(default_factory=list, max_length=25)
    recommended_tests: list[RecommendedTestIn] = Field(default_factory=list, max_length=20)
    consultation_duration_minutes: int = Field(default=20, ge=5, le=180)


class DiagnosisOut(BaseModel):
    diagnosis_code: str
    icd10_code: str
    diagnosis_name: str
    diagnosis_type: str
    severity: str
    notes: str
    diagnosed_at: datetime


class PrescriptionOut(BaseModel):
    prescription_code: str
    medication_name: str
    dosage: str
    frequency: str
    route: str
    timing: Optional[str] = None
    duration_days: int
    instructions: str
    prescribed_at: datetime
    doctor_name: Optional[str] = None
    visit_code: Optional[str] = None
    visit_date: Optional[date] = None


class RecommendedTestOut(BaseModel):
    lab_order_code: str
    sample_id: Optional[str] = None
    bill_receipt_number: Optional[str] = None
    report_access_password: Optional[str] = None
    test_name: str
    test_category: str
    priority: str
    order_status: str
    test_fee_npr: float
    currency: str = "NPR"
    ordered_at: datetime
    result_summary: Optional[str] = None


class OpdVisitRevenueOut(BaseModel):
    consultation_fee_npr: float
    recommended_tests_fee_npr: float
    total_visit_revenue_npr: float
    currency: str = "NPR"


class OpdVisitDetailOut(BaseModel):
    visit_id: int
    visit_code: str
    appointment_id: int
    appointment_code: str
    patient_id: int
    patient_code: str
    patient_name: str
    patient_registration_type: str
    doctor_id: int
    doctor_name: str
    department_id: int
    department_name: str
    visit_date: date
    scheduled_time: time
    visit_type: str
    visit_status: str
    chief_complaint: Optional[str] = None
    clinical_notes: Optional[str] = None
    examination_findings: Optional[str] = None
    vitals_summary: Optional[str] = None
    advice_and_precautions: Optional[str] = None
    follow_up_date: Optional[date] = None
    diagnoses: list[DiagnosisOut] = Field(default_factory=list)
    prescriptions: list[PrescriptionOut] = Field(default_factory=list)
    recommended_tests: list[RecommendedTestOut] = Field(default_factory=list)
    revenue: OpdVisitRevenueOut
    tables_updated: list[str] = Field(default_factory=list)


class PatientPrescriptionsResponse(BaseModel):
    patient: PatientOut
    total_visits: int
    total_prescriptions: int
    visits: list[OpdVisitDetailOut] = Field(default_factory=list)


class PatientClinicalSummaryResponse(BaseModel):
    patient: PatientOut
    total_visits: int
    completed_visits: int
    pending_visits: int
    known_allergies: list[str] = Field(default_factory=list)
    active_conditions: list[str] = Field(default_factory=list)
    current_medications: list[str] = Field(default_factory=list)
    last_visit: Optional[OpdVisitDetailOut] = None
    visit_history: list[OpdVisitDetailOut] = Field(default_factory=list)
    summary_text: str


# ---------------------------------------------------------------------------
# Stakeholder Patient Intelligence Analytics (OPD, Prescriptions, Tests, Revenue)
# ---------------------------------------------------------------------------


class DateRangeOut(BaseModel):
    start_date: date
    end_date: date
    scope: str
    label: str


class DepartmentOpdStatsOut(BaseModel):
    department_id: int
    department_name: str
    total_visits: int
    completed_visits: int
    pending_visits: int
    cancelled_visits: int
    completed_consultation_revenue_npr: float
    recommended_tests_revenue_npr: float
    total_revenue_npr: float


class OpdVisitIntelligenceOut(BaseModel):
    total_opd_visits: int
    completed_opd_visits: int
    pending_opd_visits: int
    checked_in_opd_visits: int
    cancelled_opd_visits: int
    no_show_opd_visits: int
    by_department: list[DepartmentOpdStatsOut] = Field(default_factory=list)


class RevenueIntelligenceOut(BaseModel):
    completed_consultation_revenue_npr: float
    recommended_tests_revenue_npr: float
    total_realized_revenue_npr: float
    projected_pending_consultation_revenue_npr: float
    total_recommended_tests_ordered: int
    currency: str = "NPR"


class ReturningPatientIntelligenceOut(BaseModel):
    total_unique_patients_visited: int
    total_returning_patients: int
    total_new_patients: int
    returning_patient_rate_pct: float
    repeat_visits_within_range: int


class DiseaseIntelligenceItemOut(BaseModel):
    disease_name: str
    icd10_code: Optional[str] = None
    case_count: int
    unique_patients: int
    share_pct: float
    top_department: Optional[str] = None


class PrescriptionIntelligenceOut(BaseModel):
    total_prescriptions_issued: int
    unique_medications_prescribed: int
    top_prescribed_medications: list[dict[str, Any]] = Field(default_factory=list)


class RecommendedTestsIntelligenceOut(BaseModel):
    total_tests_recommended: int
    total_tests_revenue_npr: float
    top_recommended_tests: list[dict[str, Any]] = Field(default_factory=list)


class LocationMunicipalityStatsOut(BaseModel):
    municipality: str
    unique_patients: int
    total_opd_visits: int
    share_pct: float


class LocationAreaStatsOut(BaseModel):
    location_area: str
    municipality: str
    unique_patients: int
    total_opd_visits: int


class LocationWiseIntelligenceOut(BaseModel):
    by_municipality: list[LocationMunicipalityStatsOut] = Field(default_factory=list)
    by_area: list[LocationAreaStatsOut] = Field(default_factory=list)
    top_location: Optional[str] = None


class PatientIntelligenceResponse(BaseModel):
    date_range: DateRangeOut
    opd_visits: OpdVisitIntelligenceOut
    revenue: RevenueIntelligenceOut
    returning_patients: ReturningPatientIntelligenceOut
    most_common_disease: Optional[DiseaseIntelligenceItemOut] = None
    top_diseases: list[DiseaseIntelligenceItemOut] = Field(default_factory=list)
    prescription_summary: PrescriptionIntelligenceOut
    recommended_tests_summary: RecommendedTestsIntelligenceOut
    location_wise_patients: LocationWiseIntelligenceOut


# ---------------------------------------------------------------------------
# Portal & Website User Accounts, Auth & OPD Visits List
# ---------------------------------------------------------------------------

UserType = Literal["stakeholder", "doctor", "customer"]


class UserOut(BaseModel):
    id: int
    user_code: str
    name: str
    username: str
    email: str
    user_type: UserType
    doctor_id: Optional[int] = None
    doctor_code: Optional[str] = None
    doctor_name: Optional[str] = None
    department_id: Optional[int] = None
    department_name: Optional[str] = None
    patient_id: Optional[int] = None
    patient_code: Optional[str] = None
    is_active: bool = True


class AuthLoginRequest(BaseModel):
    identifier: str = Field(..., min_length=2, max_length=160)
    password: str = Field(..., min_length=1, max_length=128)
    expected_user_type: Optional[UserType] = None


class AuthRegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    username: str = Field(..., min_length=2, max_length=80)
    email: str = Field(..., min_length=5, max_length=160)
    password: str = Field(..., min_length=6, max_length=128)
    user_type: UserType = "customer"
    phone_number: Optional[str] = Field(default=None, max_length=32)
    date_of_birth: Optional[date] = None
    gender: Optional[Literal["male", "female", "other"]] = None
    address: Optional[str] = Field(default=None, max_length=255)


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserListResponse(BaseModel):
    total: int
    items: list[UserOut] = Field(default_factory=list)


class OpdVisitListResponse(BaseModel):
    total: int
    items: list[OpdVisitDetailOut] = Field(default_factory=list)


class DoctorTodayPatientOut(BaseModel):
    appointment_code: str
    visit_code: Optional[str] = None
    appointment_time: time
    booking_status: str
    visit_status: Optional[str] = None
    patient_id: int
    patient_code: str
    patient_name: str
    patient_registration_type: str
    reason_for_visit: str


class DoctorTodayDashboardResponse(BaseModel):
    date: date
    user: UserOut
    profile: DoctorDetailOut
    total_patients_to_attend: int
    total_scheduled_patients_today: int
    pending_patients_today: int
    checked_in_patients_today: int
    completed_patients_today: int
    patients_to_attend: list[DoctorTodayPatientOut] = Field(default_factory=list)
    today_slots_summary: SlotAvailabilitySummary
    today_slots: list[SlotOut] = Field(default_factory=list)

