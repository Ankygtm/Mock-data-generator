"""Pydantic v2 request and response schemas for the Hospital OPD FastAPI service."""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Literal, Optional

from pydantic import AliasChoices, BaseModel, Field, model_validator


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
    current_medications: str = Field(default="None reported", max_length=500)
    known_allergies: str = Field(default="None known", max_length=500)
    previous_diagnoses: str = Field(default="Reported by patient during intake", max_length=500)
    previous_consultations: str = Field(default="Initial intake history", max_length=500)
    recorded_date: Optional[date] = None
    notes: Optional[str] = Field(default=None, max_length=500)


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
    phone_number: str = Field(..., min_length=6, max_length=30)
    date_of_birth: date = Field(
        ...,
        validation_alias=AliasChoices("date_of_birth", "dob"),
        description="Patient date of birth (YYYY-MM-DD). Accepts 'date_of_birth' or 'dob'.",
    )

    @model_validator(mode="after")
    def _validate_non_empty_phone(self) -> PatientLookupRequest:
        if not self.phone_number.strip():
            raise ValueError("phone_number must not be empty.")
        return self


class PatientCreateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    date_of_birth: date
    gender: Literal["Male", "Female", "Other"]
    phone_number: str = Field(..., min_length=6, max_length=30)
    email: Optional[str] = Field(default=None, max_length=150)
    address: str = Field(..., min_length=3, max_length=255)
    blood_group: Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-", "Unknown"] = "Unknown"
    medical_histories: list[MedicalHistoryIn] = Field(default_factory=list, max_length=20)
    existing_conditions: list[str] = Field(default_factory=list, max_length=20)
    known_allergies: Optional[str] = Field(default=None, max_length=500)
    current_medications: Optional[str] = Field(default=None, max_length=500)
    medical_history_notes: Optional[str] = Field(default=None, max_length=500)


class PatientOut(BaseModel):
    id: int
    patient_code: str
    full_name: str
    date_of_birth: date
    gender: str
    phone_number: str
    email: Optional[str] = None
    address: str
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
    confirmation_pdf_path: str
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
