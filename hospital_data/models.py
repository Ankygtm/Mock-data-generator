"""Normalized SQLAlchemy 2.0 models for the Hospital OPD synthetic dataset."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Tuple, Type

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, relationship


def utc_now_naive() -> datetime:
    """Return current UTC timestamp as a naive datetime for cross-DB compatibility."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    """Base declarative class for all Hospital OPD tables."""


class Department(Base):
    __tablename__ = "departments"
    __table_args__ = {
        "comment": "Hospital clinical departments and Centers of Excellence (e.g., Cardiology, Neurology).",
    }

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    department_code = Column(
        String(32),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique human-readable department code (e.g., NMC-DEPT-001).",
    )
    name = Column(
        String(100),
        unique=True,
        nullable=False,
        index=True,
        comment="Official clinical department name.",
    )
    description = Column(
        Text,
        nullable=False,
        comment="Overview of clinical scope and services offered by the department.",
    )
    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="True when the department has active doctors accepting OPD appointments.",
    )
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        comment="Dataset origin marker for safe demo-only cleanup without touching production rows.",
    )
    created_at = Column(
        DateTime,
        nullable=False,
        default=utc_now_naive,
        comment="UTC timestamp when the record was created.",
    )

    doctors = relationship("Doctor", back_populates="department")
    symptom_mappings = relationship("SymptomDepartmentMapping", back_populates="department")


class Doctor(Base):
    __tablename__ = "doctors"
    __table_args__ = {
        "comment": "Medical specialists and OPD consultants belonging to hospital departments.",
    }

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    doctor_code = Column(
        String(32),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique human-readable doctor identifier (e.g., NMC-DOC-001).",
    )
    full_name = Column(String(120), nullable=False, comment="Doctor full name with title.")
    department_id = Column(
        Integer,
        ForeignKey("departments.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing departments.id.",
    )
    designation = Column(
        String(120),
        nullable=True,
        comment="Clinical rank or title (e.g., HoD & Principal Consultant, Senior Consultant).",
    )
    specialization = Column(
        String(255),
        nullable=False,
        comment="Primary areas of clinical focus and sub-specialties.",
    )
    qualification = Column(
        String(255),
        nullable=False,
        comment="Academic degrees and medical fellowships (e.g., MBBS, MD, DM).",
    )
    years_of_experience = Column(
        Integer,
        nullable=False,
        comment="Estimated years of clinical practice.",
    )
    consultation_fee_npr = Column(
        Numeric(10, 2),
        nullable=False,
        comment="Standard OPD consultation fee in Nepalese Rupees (NPR).",
    )
    currency = Column(
        String(10),
        nullable=False,
        default="NPR",
        comment="Currency code for consultation_fee_npr (NPR).",
    )
    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="Whether the doctor is currently active for OPD booking.",
    )
    profile_url = Column(
        String(255),
        nullable=True,
        comment="Public hospital profile URL if sourced from website.",
    )
    biography = Column(
        Text,
        nullable=True,
        comment="Public professional biography and clinical background.",
    )
    clinical_interests = Column(
        Text,
        nullable=True,
        comment="Comma-separated special clinical interests and procedures.",
    )
    languages_spoken = Column(
        String(255),
        nullable=True,
        comment="Comma-separated languages spoken by the doctor.",
    )
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        comment="Dataset origin marker for safe demo-only isolation.",
    )
    created_at = Column(
        DateTime,
        nullable=False,
        default=utc_now_naive,
        comment="UTC timestamp when the record was created.",
    )

    department = relationship("Department", back_populates="doctors")
    schedules = relationship("DoctorSchedule", back_populates="doctor")
    slots = relationship("AppointmentSlot", back_populates="doctor")
    appointments = relationship("Appointment", back_populates="doctor")


class Patient(Base):
    __tablename__ = "patients"
    __table_args__ = {
        "comment": "Synthetic outpatient demographics and registration metadata (Kathmandu Valley demo patients).",
    }

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    patient_code = Column(
        String(32),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique patient registration code (e.g., PAT-0001).",
    )
    full_name = Column(String(120), nullable=False, comment="Fictional patient full name.")
    date_of_birth = Column(Date, nullable=False, comment="Patient date of birth (YYYY-MM-DD).")
    gender = Column(
        String(20),
        nullable=False,
        comment="Patient gender (Male | Female | Other).",
    )
    phone_number = Column(
        String(30),
        unique=True,
        nullable=False,
        index=True,
        comment="Fictional Nepal mobile number (+977-98000-XXXXX).",
    )
    email = Column(
        String(150),
        unique=True,
        nullable=True,
        index=True,
        comment="Optional patient email address (nullable if not provided).",
    )
    address = Column(
        String(255),
        nullable=False,
        comment="Kathmandu Valley ward, locality, and municipality address.",
    )
    municipality = Column(
        String(100),
        nullable=True,
        index=True,
        comment="Normalized municipality/city derived from address for location-wise analytics.",
    )
    location_area = Column(
        String(100),
        nullable=True,
        index=True,
        comment="Normalized neighborhood/locality derived from address.",
    )
    blood_group = Column(
        String(10),
        nullable=False,
        comment="ABO/Rh blood group (e.g., O+, A+, B+, AB+).",
    )
    registration_date = Column(
        Date,
        nullable=False,
        index=True,
        comment="Date patient registered at the hospital (<= earliest appointment_date).",
    )
    registration_type = Column(
        String(20),
        nullable=False,
        index=True,
        comment="Patient registration classification (new | returning).",
    )
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        comment="Dataset origin marker for safe demo-only isolation.",
    )
    created_at = Column(
        DateTime,
        nullable=False,
        default=utc_now_naive,
        comment="UTC timestamp when the record was created.",
    )

    medical_histories = relationship("PatientMedicalHistory", back_populates="patient")
    appointments = relationship("Appointment", back_populates="patient")


class PatientMedicalHistory(Base):
    __tablename__ = "patient_medical_histories"
    __table_args__ = {
        "comment": "Synthetic chronic conditions, medications, and allergy records used by the booking agent.",
    }

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    history_code = Column(
        String(32),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique medical history record code (e.g., HIS-0001).",
    )
    patient_id = Column(
        Integer,
        ForeignKey("patients.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing patients.id.",
    )
    condition_name = Column(
        String(120),
        nullable=False,
        comment="Recorded medical condition (e.g., Hypertension, Type 2 diabetes, Asthma).",
    )
    condition_status = Column(
        String(30),
        nullable=False,
        index=True,
        comment="Current status of condition (active | resolved | under_monitoring).",
    )
    severity = Column(
        String(20),
        nullable=False,
        comment="Severity level (mild | moderate | severe).",
    )
    current_medications = Column(
        Text,
        nullable=False,
        comment="Current synthetic medications or 'None currently (resolved)'.",
    )
    known_allergies = Column(
        Text,
        nullable=False,
        comment="Known drug or environmental allergies (e.g., Penicillin, None known).",
    )
    previous_diagnoses = Column(
        Text,
        nullable=False,
        comment="Summary of prior synthetic diagnoses for this condition.",
    )
    previous_consultations = Column(
        Text,
        nullable=False,
        comment="Summary of prior outpatient consultations.",
    )
    recorded_date = Column(
        Date,
        nullable=False,
        comment="Date when the medical history entry was recorded.",
    )
    notes = Column(
        Text,
        nullable=False,
        comment="Additional notes explicitly tagged [SYNTHETIC DEMO RECORD].",
    )
    is_synthetic = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="Flag confirming record is synthetic and not clinically validated.",
    )
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        comment="Dataset origin marker for safe demo-only isolation.",
    )
    created_at = Column(
        DateTime,
        nullable=False,
        default=utc_now_naive,
        comment="UTC timestamp when the record was created.",
    )

    patient = relationship("Patient", back_populates="medical_histories")


class DoctorSchedule(Base):
    __tablename__ = "doctor_schedules"
    __table_args__ = (
        UniqueConstraint(
            "doctor_id",
            "day_of_week",
            "session_type",
            "data_source",
            name="uq_doctor_schedule_day_session",
        ),
        {
            "comment": "Weekly recurring OPD shift templates per doctor (working days, session windows, slot duration).",
        },
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    schedule_code = Column(
        String(32),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique schedule template code (e.g., SCH-0001).",
    )
    doctor_id = Column(
        Integer,
        ForeignKey("doctors.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing doctors.id.",
    )
    department_id = Column(
        Integer,
        ForeignKey("departments.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing departments.id (must match doctor's department).",
    )
    day_of_week = Column(
        Integer,
        nullable=False,
        comment="Python weekday index (0=Monday .. 5=Saturday, 6=Sunday).",
    )
    day_name = Column(
        String(15),
        nullable=False,
        comment="Human-readable day name (Sunday .. Saturday).",
    )
    session_type = Column(
        String(20),
        nullable=False,
        comment="OPD shift label (morning | afternoon | evening).",
    )
    opd_start_time = Column(Time, nullable=False, comment="OPD session start time (HH:MM:SS).")
    opd_end_time = Column(Time, nullable=False, comment="OPD session end time (HH:MM:SS).")
    slot_duration_minutes = Column(
        Integer,
        nullable=False,
        comment="Consultation slot length in minutes (e.g., 10, 15, 20, 30, 45).",
    )
    is_working_day = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="True if doctor holds OPD on this weekday.",
    )
    is_reduced_hours = Column(
        Boolean,
        nullable=False,
        default=False,
        comment="True for reduced-hour shifts (e.g., Saturday morning OPD).",
    )
    effective_from = Column(
        Date,
        nullable=False,
        comment="Start date of the schedule validity window.",
    )
    effective_to = Column(
        Date,
        nullable=False,
        comment="End date of the schedule validity window.",
    )
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        comment="Dataset origin marker for safe demo-only isolation.",
    )
    created_at = Column(
        DateTime,
        nullable=False,
        default=utc_now_naive,
        comment="UTC timestamp when the record was created.",
    )

    doctor = relationship("Doctor", back_populates="schedules")
    department = relationship("Department")
    slots = relationship("AppointmentSlot", back_populates="schedule")


class AppointmentSlot(Base):
    __tablename__ = "appointment_slots"
    __table_args__ = (
        UniqueConstraint(
            "doctor_id",
            "slot_date",
            "start_time",
            name="uq_doctor_slot_datetime",
        ),
        {
            "comment": "Concrete dated consultation time slots expanded from doctor_schedules.",
        },
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    slot_code = Column(
        String(40),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique slot identifier (e.g., SLT-000001).",
    )
    schedule_id = Column(
        Integer,
        ForeignKey("doctor_schedules.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing doctor_schedules.id.",
    )
    doctor_id = Column(
        Integer,
        ForeignKey("doctors.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing doctors.id.",
    )
    department_id = Column(
        Integer,
        ForeignKey("departments.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing departments.id.",
    )
    slot_date = Column(
        Date,
        nullable=False,
        index=True,
        comment="Calendar date of the consultation slot.",
    )
    start_time = Column(Time, nullable=False, comment="Slot start time.")
    end_time = Column(Time, nullable=False, comment="Slot end time.")
    session_type = Column(
        String(20),
        nullable=False,
        comment="Session block (morning | afternoon | evening).",
    )
    slot_duration_minutes = Column(
        Integer,
        nullable=False,
        comment="Slot duration in minutes.",
    )
    status = Column(
        String(20),
        nullable=False,
        index=True,
        comment="Slot availability status (available | booked | unavailable).",
    )
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        comment="Dataset origin marker for safe demo-only isolation.",
    )
    created_at = Column(
        DateTime,
        nullable=False,
        default=utc_now_naive,
        comment="UTC timestamp when the record was created.",
    )

    schedule = relationship("DoctorSchedule", back_populates="slots")
    doctor = relationship("Doctor", back_populates="slots")
    department = relationship("Department")


class Appointment(Base):
    __tablename__ = "appointments"
    __table_args__ = {
        "comment": "Patient OPD appointment bookings across historical, current, and future dates.",
    }

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    appointment_code = Column(
        String(32),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique appointment reference code (e.g., APT-00001).",
    )
    patient_id = Column(
        Integer,
        ForeignKey("patients.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing patients.id.",
    )
    doctor_id = Column(
        Integer,
        ForeignKey("doctors.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing doctors.id.",
    )
    department_id = Column(
        Integer,
        ForeignKey("departments.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing departments.id.",
    )
    slot_id = Column(
        Integer,
        ForeignKey("appointment_slots.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing appointment_slots.id (released when cancelled).",
    )
    appointment_date = Column(
        Date,
        nullable=False,
        index=True,
        comment="Scheduled appointment date.",
    )
    appointment_time = Column(Time, nullable=False, comment="Scheduled appointment start time.")
    reason_for_visit = Column(
        String(255),
        nullable=False,
        comment="Patient chief complaint or reason for OPD visit.",
    )
    booking_status = Column(
        String(30),
        nullable=False,
        index=True,
        comment="Lifecycle status (completed | cancelled | no_show | checked_in | confirmed | pending_confirmation).",
    )
    booking_channel = Column(
        String(30),
        nullable=False,
        index=True,
        comment="Channel used to book (website | mobile_app | call_center | walk_in | ai_booking_agent).",
    )
    booking_timestamp = Column(
        DateTime,
        nullable=False,
        comment="Timestamp when the appointment was created (<= scheduled datetime).",
    )
    confirmation_status = Column(
        String(30),
        nullable=False,
        index=True,
        comment="Booking confirmation state (confirmed | pending | cancelled).",
    )
    check_in_time = Column(
        DateTime,
        nullable=True,
        comment="Timestamp when the patient checked in at OPD reception (for completed/checked_in).",
    )
    cancellation_reason = Column(
        String(255),
        nullable=True,
        comment="Reason recorded if booking_status is cancelled.",
    )
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        comment="Dataset origin marker for safe demo-only isolation.",
    )
    created_at = Column(
        DateTime,
        nullable=False,
        default=utc_now_naive,
        comment="UTC timestamp when the record was created.",
    )

    patient = relationship("Patient", back_populates="appointments")
    doctor = relationship("Doctor", back_populates="appointments")
    department = relationship("Department")
    slot = relationship("AppointmentSlot")
    visit = relationship("OpdVisit", back_populates="appointment", uselist=False)


class OpdVisit(Base):
    __tablename__ = "opd_visits"
    __table_args__ = {
        "comment": "Completed OPD consultation encounters linked 1-to-1 with completed appointments.",
    }

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    visit_code = Column(
        String(32),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique OPD visit code (e.g., VIS-00001).",
    )
    appointment_id = Column(
        Integer,
        ForeignKey("appointments.id"),
        unique=True,
        nullable=False,
        index=True,
        comment="1-to-1 foreign key referencing appointments.id (only for completed bookings).",
    )
    patient_id = Column(
        Integer,
        ForeignKey("patients.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing patients.id.",
    )
    doctor_id = Column(
        Integer,
        ForeignKey("doctors.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing doctors.id.",
    )
    department_id = Column(
        Integer,
        ForeignKey("departments.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing departments.id.",
    )
    visit_date = Column(Date, nullable=False, index=True, comment="Date of OPD visit (scheduled or completed).")
    scheduled_time = Column(Time, nullable=False, comment="Originally scheduled appointment time.")
    check_in_time = Column(DateTime, nullable=True, comment="Patient OPD check-in timestamp (null while pending).")
    consultation_start_time = Column(
        DateTime,
        nullable=True,
        comment="Timestamp when doctor began consultation (>= check_in_time; null until completed).",
    )
    consultation_end_time = Column(
        DateTime,
        nullable=True,
        comment="Timestamp when consultation finished (> consultation_start_time; null until completed).",
    )
    waiting_time_minutes = Column(
        Integer,
        nullable=True,
        comment="Minutes waited between check_in_time and consultation_start_time (null until completed).",
    )
    appointment_delay_minutes = Column(
        Integer,
        nullable=True,
        comment="Minutes consultation_start_time occurred after scheduled_time (>= 0; null until completed).",
    )
    consultation_duration_minutes = Column(
        Integer,
        nullable=True,
        comment="Consultation length in minutes (null until completed).",
    )
    visit_type = Column(
        String(30),
        nullable=False,
        comment="Visit category (new_consultation | follow_up | routine_checkup).",
    )
    consultation_fee_npr = Column(
        Numeric(10, 2),
        nullable=False,
        comment="Consultation fee billed in Nepalese Rupees (NPR).",
    )
    currency = Column(
        String(10),
        nullable=False,
        default="NPR",
        comment="Currency code for consultation_fee_npr (NPR).",
    )
    visit_status = Column(
        String(30),
        nullable=False,
        default="completed",
        index=True,
        comment="Encounter status (pending | checked_in | completed | cancelled | no_show).",
    )
    chief_complaint = Column(
        Text,
        nullable=True,
        comment="Presenting chief complaint confirmed by doctor.",
    )
    clinical_notes = Column(
        Text,
        nullable=True,
        comment="Doctor clinical assessment and history of present illness.",
    )
    examination_findings = Column(
        Text,
        nullable=True,
        comment="Physical examination findings recorded by doctor.",
    )
    vitals_summary = Column(
        Text,
        nullable=True,
        comment="Optional vitals recorded during visit (e.g., BP, HR, Temp, SpO2, Weight).",
    )
    advice_and_precautions = Column(
        Text,
        nullable=True,
        comment="Doctor lifestyle advice, diet guidance, and warning precautions.",
    )
    follow_up_date = Column(
        Date,
        nullable=True,
        comment="Recommended follow-up appointment date.",
    )
    recommended_tests_fee_npr = Column(
        Numeric(10, 2),
        nullable=False,
        default=Decimal("0.00"),
        comment="Total NPR fee of diagnostic tests recommended during this OPD visit.",
    )
    total_visit_revenue_npr = Column(
        Numeric(10, 2),
        nullable=True,
        comment="Total visit revenue in NPR (consultation_fee_npr + recommended_tests_fee_npr).",
    )
    is_synthetic = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="Flag confirming encounter record is synthetic demo data.",
    )
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        comment="Dataset origin marker for safe demo-only isolation.",
    )
    created_at = Column(
        DateTime,
        nullable=False,
        default=utc_now_naive,
        comment="UTC timestamp when the record was created.",
    )

    appointment = relationship("Appointment", back_populates="visit")
    patient = relationship("Patient")
    doctor = relationship("Doctor")
    department = relationship("Department")
    diagnoses = relationship("Diagnosis", back_populates="visit")
    prescriptions = relationship("Prescription", back_populates="visit")
    lab_orders = relationship("LabOrder", back_populates="visit")


class Diagnosis(Base):
    __tablename__ = "diagnoses"
    __table_args__ = {
        "comment": "Synthetic ICD-10 diagnosis records linked to completed OPD visits.",
    }

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    diagnosis_code = Column(
        String(32),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique diagnosis record code (e.g., DX-00001).",
    )
    visit_id = Column(
        Integer,
        ForeignKey("opd_visits.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing opd_visits.id.",
    )
    patient_id = Column(
        Integer,
        ForeignKey("patients.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing patients.id.",
    )
    doctor_id = Column(
        Integer,
        ForeignKey("doctors.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing doctors.id.",
    )
    icd10_code = Column(String(20), nullable=False, comment="Synthetic ICD-10 classification code.")
    diagnosis_name = Column(String(150), nullable=False, comment="Diagnosis description.")
    diagnosis_type = Column(
        String(20),
        nullable=False,
        comment="Diagnosis role (primary | secondary).",
    )
    severity = Column(
        String(20),
        nullable=False,
        comment="Severity level (mild | moderate | severe).",
    )
    notes = Column(
        Text,
        nullable=False,
        comment="Clinical note explicitly marked [SYNTHETIC DEMO RECORD].",
    )
    diagnosed_at = Column(DateTime, nullable=False, comment="Timestamp diagnosis was recorded.")
    is_synthetic = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="Flag confirming diagnosis is synthetic demo data.",
    )
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        comment="Dataset origin marker for safe demo-only isolation.",
    )

    visit = relationship("OpdVisit", back_populates="diagnoses")


class Prescription(Base):
    __tablename__ = "prescriptions"
    __table_args__ = {
        "comment": "Synthetic medication prescriptions generated safely against patient allergy records.",
    }

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    prescription_code = Column(
        String(32),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique prescription record code (e.g., RX-00001).",
    )
    visit_id = Column(
        Integer,
        ForeignKey("opd_visits.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing opd_visits.id.",
    )
    patient_id = Column(
        Integer,
        ForeignKey("patients.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing patients.id.",
    )
    doctor_id = Column(
        Integer,
        ForeignKey("doctors.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing doctors.id.",
    )
    medication_name = Column(String(150), nullable=False, comment="Prescribed medication name.")
    dosage = Column(String(60), nullable=False, comment="Dose strength (e.g., 500 mg).")
    frequency = Column(String(60), nullable=False, comment="Dosing schedule (e.g., BID, Once daily).")
    route = Column(
        String(40),
        nullable=False,
        default="Oral",
        comment="Route of administration (e.g., Oral, Topical, Inhaled, IV, Drops).",
    )
    timing = Column(
        String(80),
        nullable=True,
        comment="Administration timing (e.g., After meals, Before breakfast, At bedtime).",
    )
    duration_days = Column(Integer, nullable=False, comment="Prescribed course length in days.")
    instructions = Column(
        Text,
        nullable=False,
        comment="Patient administration instructions tagged [SYNTHETIC DEMO RECORD].",
    )
    prescribed_at = Column(DateTime, nullable=False, comment="Timestamp prescription was issued.")
    is_synthetic = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="Flag confirming prescription is synthetic demo data.",
    )
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        comment="Dataset origin marker for safe demo-only isolation.",
    )

    visit = relationship("OpdVisit", back_populates="prescriptions")


class LabOrder(Base):
    __tablename__ = "lab_orders"
    __table_args__ = {
        "comment": "Diagnostic lab orders with receipt SID (sample_id) and password for online report lookup.",
    }

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    lab_order_code = Column(
        String(32),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique internal lab order code (e.g., LAB-00001).",
    )
    visit_id = Column(
        Integer,
        ForeignKey("opd_visits.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing opd_visits.id.",
    )
    patient_id = Column(
        Integer,
        ForeignKey("patients.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing patients.id.",
    )
    doctor_id = Column(
        Integer,
        ForeignKey("doctors.id"),
        nullable=False,
        index=True,
        comment="Foreign key referencing doctors.id.",
    )
    test_name = Column(String(150), nullable=False, comment="Diagnostic test name.")
    test_category = Column(
        String(60),
        nullable=False,
        comment="Laboratory section (e.g., Hematology, Biochemistry, Radiology).",
    )
    priority = Column(
        String(20),
        nullable=False,
        comment="Order urgency (routine | urgent).",
    )
    order_status = Column(
        String(30),
        nullable=False,
        comment="Processing state (ordered | sample_collected | in_progress | completed).",
    )
    test_fee_npr = Column(
        Numeric(10, 2),
        nullable=False,
        comment="Diagnostic test fee in Nepalese Rupees (NPR).",
    )
    currency = Column(
        String(10),
        nullable=False,
        default="NPR",
        comment="Currency code for test_fee_npr (NPR).",
    )
    ordered_at = Column(DateTime, nullable=False, comment="Timestamp the test was ordered.")
    sample_id = Column(
        String(32),
        unique=True,
        nullable=True,
        index=True,
        comment="Sample Number (SID) printed on patient lab bill/receipt for online report lookup.",
    )
    report_access_password = Column(
        String(32),
        nullable=True,
        comment="Receipt password paired with sample_id (SID) to view/download lab report online.",
    )
    bill_receipt_number = Column(
        String(32),
        nullable=True,
        index=True,
        comment="Hospital billing receipt number associated with the lab order.",
    )
    result_summary = Column(
        Text,
        nullable=True,
        comment="Synthetic diagnostic result summary (populated when order_status=completed).",
    )
    is_synthetic = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="Flag confirming lab order and results are synthetic demo data.",
    )
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        comment="Dataset origin marker for safe demo-only isolation.",
    )

    visit = relationship("OpdVisit", back_populates="lab_orders")


class SymptomDepartmentMapping(Base):
    __tablename__ = "symptom_department_mappings"
    __table_args__ = {
        "comment": "Symptom keyword to clinical department triage rules for the external booking AI agent.",
    }

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    mapping_code = Column(
        String(32),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique mapping identifier (e.g., SYM-001).",
    )
    symptom_keyword = Column(
        String(120),
        nullable=False,
        index=True,
        comment="Symptom phrase or keyword (e.g., chest pain, migraine, skin rash).",
    )
    department_id = Column(
        Integer,
        ForeignKey("departments.id"),
        nullable=False,
        index=True,
        comment="Target department foreign key referencing departments.id.",
    )
    priority_weight = Column(
        Integer,
        nullable=False,
        default=1,
        comment="Ranking weight (higher = stronger triage match).",
    )
    notes = Column(
        String(255),
        nullable=False,
        comment="Triage rule explanation tagged [SYNTHETIC DEMO RECORD].",
    )
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        comment="Dataset origin marker for safe demo-only isolation.",
    )

    department = relationship("Department", back_populates="symptom_mappings")


class HealthPackage(Base):
    __tablename__ = "health_packages"
    __table_args__ = {
        "comment": "Preventive wellness and diagnostic health checkup packages with NPR pricing and test inclusions.",
    }

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    package_code = Column(
        String(32),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique package code (e.g., NMC-PKG-001).",
    )
    name = Column(
        String(150),
        unique=True,
        nullable=False,
        index=True,
        comment="Official health checkup package name.",
    )
    description = Column(
        Text,
        nullable=False,
        comment="Overview of the preventive screening package and target audience.",
    )
    included_tests = Column(
        Text,
        nullable=True,
        comment="Semicolon-separated diagnostic tests included in the package.",
    )
    price_npr = Column(
        Numeric(10, 2),
        nullable=False,
        comment="Discounted/offer package price in Nepalese Rupees (NPR).",
    )
    original_price_npr = Column(
        Numeric(10, 2),
        nullable=True,
        comment="Original un-discounted package price in NPR.",
    )
    savings_npr = Column(
        Numeric(10, 2),
        nullable=True,
        comment="Total NPR savings compared to original_price_npr.",
    )
    currency = Column(
        String(10),
        nullable=False,
        default="NPR",
        comment="Currency code for package pricing (NPR).",
    )
    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="Whether the health package is currently available for booking.",
    )
    source_url = Column(
        String(255),
        nullable=True,
        comment="Public source URL of the package on nepalmediciti.com.",
    )
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        comment="Dataset origin marker for safe demo-only isolation.",
    )
    created_at = Column(
        DateTime,
        nullable=False,
        default=utc_now_naive,
        comment="UTC timestamp when the record was created.",
    )


class UserAccount(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "user_type IN ('stakeholder', 'doctor', 'customer')",
            name="ck_users_user_type",
        ),
        {
            "comment": "Portal and website user accounts for stakeholder, doctor, and customer roles.",
        },
    )

    id = Column(Integer, primary_key=True, autoincrement=True, comment="Surrogate primary key.")
    user_code = Column(
        String(20),
        unique=True,
        nullable=False,
        index=True,
        comment="Business user identifier (e.g., USR-0001).",
    )
    name = Column(
        String(120),
        nullable=False,
        comment="Display full name for portal, customer views, and AI assistant context.",
    )
    username = Column(
        String(80),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique login username.",
    )
    email = Column(
        String(160),
        unique=True,
        nullable=False,
        index=True,
        comment="Unique login email address.",
    )
    password_hash = Column(
        String(255),
        nullable=False,
        comment="PBKDF2-SHA256 salted password hash.",
    )
    user_type = Column(
        String(20),
        nullable=False,
        index=True,
        comment="User role: stakeholder, doctor, or customer.",
    )
    doctor_id = Column(
        Integer,
        ForeignKey("doctors.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Linked doctor row when user_type='doctor'.",
    )
    patient_id = Column(
        Integer,
        ForeignKey("patients.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Linked patient row when user_type='customer'.",
    )
    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        comment="Whether this account is active for login.",
    )
    data_source = Column(
        String(64),
        nullable=False,
        index=True,
        comment="Dataset origin marker for safe demo-only isolation.",
    )
    created_at = Column(
        DateTime,
        nullable=False,
        default=utc_now_naive,
        comment="UTC timestamp when the account was created.",
    )

    doctor = relationship("Doctor")
    patient = relationship("Patient")


# Child-to-parent order for safe demo-only deletion
DELETE_ORDER: Tuple[Type[Base], ...] = (
    UserAccount,
    LabOrder,
    Prescription,
    Diagnosis,
    OpdVisit,
    Appointment,
    AppointmentSlot,
    DoctorSchedule,
    PatientMedicalHistory,
    SymptomDepartmentMapping,
    HealthPackage,
    Patient,
    Doctor,
    Department,
)

# Parent-to-child order of all Hospital OPD models
MODEL_ORDER: Tuple[Type[Base], ...] = (
    Department,
    Doctor,
    Patient,
    PatientMedicalHistory,
    DoctorSchedule,
    AppointmentSlot,
    Appointment,
    OpdVisit,
    Diagnosis,
    Prescription,
    LabOrder,
    SymptomDepartmentMapping,
    HealthPackage,
    UserAccount,
)
