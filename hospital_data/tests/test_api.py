"""End-to-end tests for the Hospital OPD External Patient Booking FastAPI service."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from hospital_data.api.app import create_app
from hospital_data.generate_mock_data import _match_department
from hospital_data.models import (
    AppointmentSlot,
    Base,
    Department,
    Doctor,
    DoctorSchedule,
    HealthPackage,
    LabOrder,
    OpdVisit,
    Patient,
    PatientMedicalHistory,
    Appointment,
    SymptomDepartmentMapping,
)


@pytest.fixture()
def api_client(tmp_path: Path):
    """Create an isolated in-memory SQLite database seeded with realistic OPD records."""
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

    today = date.today()
    tomorrow = today + timedelta(days=1)
    yesterday = today - timedelta(days=1)
    marker = "TEST_DEMO"

    with SessionLocal() as db:
        dept_card = Department(
            department_code="NMC-DEPT-001",
            name="Cardiology",
            description="Cardiovascular outpatient care.",
            is_active=True,
            data_source=marker,
        )
        dept_neuro = Department(
            department_code="NMC-DEPT-002",
            name="Neurology",
            description="Neurological outpatient care.",
            is_active=True,
            data_source=marker,
        )
        dept_ortho = Department(
            department_code="NMC-DEPT-003",
            name="Orthopaedic Surgery",
            description="Bone, joint, knee, and spine care.",
            is_active=True,
            data_source=marker,
        )
        dept_gastro = Department(
            department_code="NMC-DEPT-004",
            name="Gastroenterology, Hepatology and Endoscopy",
            description="Digestive, gastric, and abdominal care.",
            is_active=True,
            data_source=marker,
        )
        db.add_all([dept_card, dept_neuro, dept_ortho, dept_gastro])
        db.flush()

        doc_card = Doctor(
            doctor_code="NMC-DOC-001",
            full_name="Dr. Ramesh Sharma",
            department_id=dept_card.id,
            designation="Senior Consultant",
            specialization="Interventional Cardiology",
            qualification="MBBS, MD, DM (Cardiology)",
            years_of_experience=14,
            consultation_fee_npr=Decimal("1200.00"),
            currency="NPR",
            is_active=True,
            languages_spoken="ENGLISH, NEPALI",
            data_source=marker,
        )
        doc_neuro = Doctor(
            doctor_code="NMC-DOC-002",
            full_name="Dr. Sita Adhikari",
            department_id=dept_neuro.id,
            designation="Consultant",
            specialization="Headache & Migraine",
            qualification="MBBS, MD, DM (Neurology)",
            years_of_experience=9,
            consultation_fee_npr=Decimal("1100.00"),
            currency="NPR",
            is_active=True,
            languages_spoken="ENGLISH, NEPALI",
            data_source=marker,
        )
        doc_ortho = Doctor(
            doctor_code="NMC-DOC-003",
            full_name="Dr. Bikram Gurung",
            department_id=dept_ortho.id,
            designation="Consultant",
            specialization="Joint & Spine Surgery",
            qualification="MBBS, MS (Orthopaedics)",
            years_of_experience=11,
            consultation_fee_npr=Decimal("1000.00"),
            currency="NPR",
            is_active=True,
            languages_spoken="ENGLISH, NEPALI",
            data_source=marker,
        )
        doc_gastro = Doctor(
            doctor_code="NMC-DOC-004",
            full_name="Dr. Anjali Karki",
            department_id=dept_gastro.id,
            designation="Consultant",
            specialization="Gastroenterology & Hepatology",
            qualification="MBBS, MD, DM (Gastroenterology)",
            years_of_experience=8,
            consultation_fee_npr=Decimal("1050.00"),
            currency="NPR",
            is_active=True,
            languages_spoken="ENGLISH, NEPALI",
            data_source=marker,
        )
        db.add_all([doc_card, doc_neuro, doc_ortho, doc_gastro])
        db.flush()

        db.add_all(
            [
                SymptomDepartmentMapping(
                    mapping_code="SYM-001",
                    symptom_keyword="chest pain",
                    department_id=dept_card.id,
                    priority_weight=10,
                    notes="[SYNTHETIC DEMO RECORD] Cardiac triage",
                    data_source=marker,
                ),
                SymptomDepartmentMapping(
                    mapping_code="SYM-002",
                    symptom_keyword="migraine",
                    department_id=dept_neuro.id,
                    priority_weight=10,
                    notes="[SYNTHETIC DEMO RECORD] Neuro triage",
                    data_source=marker,
                ),
                SymptomDepartmentMapping(
                    mapping_code="SYM-003",
                    symptom_keyword="ghuda dukhxa",
                    department_id=dept_ortho.id,
                    priority_weight=10,
                    notes="[SYNTHETIC DEMO RECORD] Nepali: knee pain",
                    data_source=marker,
                ),
                SymptomDepartmentMapping(
                    mapping_code="SYM-004",
                    symptom_keyword="घुँडा दुख्छ",
                    department_id=dept_ortho.id,
                    priority_weight=10,
                    notes="[SYNTHETIC DEMO RECORD] Nepali Devanagari: knee pain",
                    data_source=marker,
                ),
                SymptomDepartmentMapping(
                    mapping_code="SYM-005",
                    symptom_keyword="pet gududud hunxa",
                    department_id=dept_gastro.id,
                    priority_weight=10,
                    notes="[SYNTHETIC DEMO RECORD] Nepali: stomach rumbling",
                    data_source=marker,
                ),
                SymptomDepartmentMapping(
                    mapping_code="SYM-006",
                    symptom_keyword="pet gudgud hunxa",
                    department_id=dept_gastro.id,
                    priority_weight=10,
                    notes="[SYNTHETIC DEMO RECORD] Nepali: stomach rumbling",
                    data_source=marker,
                ),
                SymptomDepartmentMapping(
                    mapping_code="SYM-007",
                    symptom_keyword="chhati dukhxa",
                    department_id=dept_card.id,
                    priority_weight=10,
                    notes="[SYNTHETIC DEMO RECORD] Nepali: chest pain",
                    data_source=marker,
                ),
                SymptomDepartmentMapping(
                    mapping_code="SYM-008",
                    symptom_keyword="tauko dukhxa",
                    department_id=dept_neuro.id,
                    priority_weight=10,
                    notes="[SYNTHETIC DEMO RECORD] Nepali: headache",
                    data_source=marker,
                ),
            ]
        )

        sched_card = DoctorSchedule(
            schedule_code="SCH-0001",
            doctor_id=doc_card.id,
            department_id=dept_card.id,
            day_of_week=tomorrow.weekday(),
            day_name=tomorrow.strftime("%A"),
            session_type="morning",
            opd_start_time=time(9, 0),
            opd_end_time=time(10, 0),
            slot_duration_minutes=30,
            is_working_day=True,
            is_reduced_hours=False,
            effective_from=yesterday,
            effective_to=tomorrow + timedelta(days=7),
            data_source=marker,
        )
        sched_neuro = DoctorSchedule(
            schedule_code="SCH-0002",
            doctor_id=doc_neuro.id,
            department_id=dept_neuro.id,
            day_of_week=tomorrow.weekday(),
            day_name=tomorrow.strftime("%A"),
            session_type="morning",
            opd_start_time=time(10, 0),
            opd_end_time=time(11, 0),
            slot_duration_minutes=30,
            is_working_day=True,
            is_reduced_hours=False,
            effective_from=yesterday,
            effective_to=tomorrow + timedelta(days=7),
            data_source=marker,
        )
        sched_ortho = DoctorSchedule(
            schedule_code="SCH-0003",
            doctor_id=doc_ortho.id,
            department_id=dept_ortho.id,
            day_of_week=tomorrow.weekday(),
            day_name=tomorrow.strftime("%A"),
            session_type="morning",
            opd_start_time=time(11, 0),
            opd_end_time=time(12, 0),
            slot_duration_minutes=30,
            is_working_day=True,
            is_reduced_hours=False,
            effective_from=yesterday,
            effective_to=tomorrow + timedelta(days=7),
            data_source=marker,
        )
        sched_gastro = DoctorSchedule(
            schedule_code="SCH-0004",
            doctor_id=doc_gastro.id,
            department_id=dept_gastro.id,
            day_of_week=tomorrow.weekday(),
            day_name=tomorrow.strftime("%A"),
            session_type="morning",
            opd_start_time=time(12, 0),
            opd_end_time=time(13, 0),
            slot_duration_minutes=30,
            is_working_day=True,
            is_reduced_hours=False,
            effective_from=yesterday,
            effective_to=tomorrow + timedelta(days=7),
            data_source=marker,
        )
        db.add_all([sched_card, sched_neuro, sched_ortho, sched_gastro])
        db.flush()

        slot_past = AppointmentSlot(
            slot_code="SLT-000001",
            schedule_id=sched_card.id,
            doctor_id=doc_card.id,
            department_id=dept_card.id,
            slot_date=yesterday,
            start_time=time(9, 0),
            end_time=time(9, 30),
            session_type="morning",
            slot_duration_minutes=30,
            status="booked",
            data_source=marker,
        )
        slot_avail_1 = AppointmentSlot(
            slot_code="SLT-000002",
            schedule_id=sched_card.id,
            doctor_id=doc_card.id,
            department_id=dept_card.id,
            slot_date=tomorrow,
            start_time=time(9, 0),
            end_time=time(9, 30),
            session_type="morning",
            slot_duration_minutes=30,
            status="available",
            data_source=marker,
        )
        slot_avail_2 = AppointmentSlot(
            slot_code="SLT-000003",
            schedule_id=sched_card.id,
            doctor_id=doc_card.id,
            department_id=dept_card.id,
            slot_date=tomorrow,
            start_time=time(9, 30),
            end_time=time(10, 0),
            session_type="morning",
            slot_duration_minutes=30,
            status="available",
            data_source=marker,
        )
        slot_neuro_1 = AppointmentSlot(
            slot_code="SLT-000004",
            schedule_id=sched_neuro.id,
            doctor_id=doc_neuro.id,
            department_id=dept_neuro.id,
            slot_date=tomorrow,
            start_time=time(10, 0),
            end_time=time(10, 30),
            session_type="morning",
            slot_duration_minutes=30,
            status="available",
            data_source=marker,
        )
        slot_ortho_1 = AppointmentSlot(
            slot_code="SLT-000005",
            schedule_id=sched_ortho.id,
            doctor_id=doc_ortho.id,
            department_id=dept_ortho.id,
            slot_date=tomorrow,
            start_time=time(11, 0),
            end_time=time(11, 30),
            session_type="morning",
            slot_duration_minutes=30,
            status="available",
            data_source=marker,
        )
        slot_gastro_1 = AppointmentSlot(
            slot_code="SLT-000006",
            schedule_id=sched_gastro.id,
            doctor_id=doc_gastro.id,
            department_id=dept_gastro.id,
            slot_date=tomorrow,
            start_time=time(12, 0),
            end_time=time(12, 30),
            session_type="morning",
            slot_duration_minutes=30,
            status="available",
            data_source=marker,
        )
        db.add_all([slot_past, slot_avail_1, slot_avail_2, slot_neuro_1, slot_ortho_1, slot_gastro_1])
        db.flush()

        existing_pat = Patient(
            patient_code="PAT-0001",
            full_name="Aarav Shrestha",
            date_of_birth=date(1988, 5, 10),
            gender="Male",
            phone_number="+977-98000-00001",
            email="aarav@demo.hospital.example",
            address="Ward 10, Baneshwor, Kathmandu",
            blood_group="O+",
            registration_date=yesterday - timedelta(days=30),
            registration_type="returning",
            data_source=marker,
        )
        db.add(existing_pat)
        db.flush()

        db.add(
            PatientMedicalHistory(
                history_code="HIS-0001",
                patient_id=existing_pat.id,
                condition_name="Hypertension",
                condition_status="active",
                severity="moderate",
                current_medications="Amlodipine 5 mg OD",
                known_allergies="Penicillin",
                previous_diagnoses="Stage 1 hypertension",
                previous_consultations="Cardiology OPD",
                recorded_date=yesterday - timedelta(days=10),
                notes="[SYNTHETIC DEMO RECORD]",
                is_synthetic=True,
                data_source=marker,
            )
        )

        past_appt = Appointment(
            appointment_code="APT-00001",
            patient_id=existing_pat.id,
            doctor_id=doc_card.id,
            department_id=dept_card.id,
            slot_id=slot_past.id,
            appointment_date=yesterday,
            appointment_time=time(9, 0),
            reason_for_visit="BP follow-up",
            booking_status="completed",
            booking_channel="website",
            booking_timestamp=datetime.combine(yesterday - timedelta(days=1), time(10, 0)),
            confirmation_status="confirmed",
            check_in_time=datetime.combine(yesterday, time(8, 50)),
            data_source=marker,
        )
        db.add(past_appt)
        db.flush()

        past_visit = OpdVisit(
            visit_code="VIS-00001",
            appointment_id=past_appt.id,
            patient_id=existing_pat.id,
            doctor_id=doc_card.id,
            department_id=dept_card.id,
            visit_date=yesterday,
            scheduled_time=time(9, 0),
            check_in_time=datetime.combine(yesterday, time(8, 50)),
            consultation_start_time=datetime.combine(yesterday, time(9, 5)),
            consultation_end_time=datetime.combine(yesterday, time(9, 25)),
            waiting_time_minutes=15,
            appointment_delay_minutes=5,
            consultation_duration_minutes=20,
            visit_type="follow_up",
            consultation_fee_npr=Decimal("1200.00"),
            currency="NPR",
            visit_status="completed",
            is_synthetic=True,
            data_source=marker,
        )
        db.add(past_visit)
        db.flush()

        db.add(
            LabOrder(
                lab_order_code="LAB-00001",
                visit_id=past_visit.id,
                patient_id=existing_pat.id,
                doctor_id=doc_card.id,
                test_name="Fasting Lipid Profile",
                test_category="Biochemistry",
                priority="routine",
                order_status="completed",
                test_fee_npr=Decimal("950.00"),
                currency="NPR",
                ordered_at=datetime.combine(yesterday, time(9, 22)),
                sample_id="SID-2026-00001",
                report_access_password="NMC-654321",
                bill_receipt_number="BILL-2026-00001",
                result_summary="[SYNTHETIC DEMO RECORD] LDL borderline elevated.",
                is_synthetic=True,
                data_source=marker,
            )
        )

        db.add(
            HealthPackage(
                package_code="NMC-PKG-001",
                name="Basic Health Package",
                description="Essential preventive health checkup.",
                included_tests="CBC; Lipid Profile; LFT; RFT",
                price_npr=Decimal("8500.00"),
                original_price_npr=Decimal("11300.00"),
                savings_npr=Decimal("2800.00"),
                currency="NPR",
                is_active=True,
                data_source=marker,
            )
        )
        db.commit()

    app = create_app(engine=engine, confirmations_dir=tmp_path / "confirmations")
    with TestClient(app) as client:
        yield client
    engine.dispose()


def test_steps_1_2_3_triage_and_slots(api_client: TestClient) -> None:
    # Step 1 & 2: Symptom triage ("chest pain" -> Cardiology, non-diagnostic disclaimer)
    res = api_client.post(
        "/api/v1/triage/recommend",
        json={"symptoms": "I've been experiencing chest pain."},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["matched_by"] == "symptom_triage"
    assert body["recommended_department"]["name"] == "Cardiology"
    assert "not a medical diagnosis" in body["disclaimer"].lower()
    assert len(body["recommended_doctors"]) == 1
    doc_rec = body["recommended_doctors"][0]
    assert doc_rec["doctor"]["full_name"] == "Dr. Ramesh Sharma"
    assert doc_rec["next_available_slot"]["status"] == "available"

    # Direct department preference ("cardiologist")
    res_dept = api_client.post(
        "/api/v1/triage/recommend",
        json={"department_name": "cardiologist"},
    )
    assert res_dept.status_code == 200
    assert res_dept.json()["recommended_department"]["name"] == "Cardiology"

    # Direct doctor preference ("Dr. Sharma")
    res_doc = api_client.post(
        "/api/v1/triage/recommend",
        json={"doctor_name": "Dr. Sharma"},
    )
    assert res_doc.status_code == 200
    assert res_doc.json()["matched_by"] == "doctor_preference"
    assert res_doc.json()["recommended_doctors"][0]["doctor"]["full_name"] == "Dr. Ramesh Sharma"

    # Step 3: Doctor-wise and Department-wise slots
    doc_id = doc_rec["doctor"]["id"]
    dept_id = body["recommended_department"]["id"]

    slots_doc = api_client.get(f"/api/v1/doctors/{doc_id}/slots", params={"status_filter": "all"})
    assert slots_doc.status_code == 200
    assert slots_doc.json()["summary"]["available_slots"] == 2
    assert slots_doc.json()["summary"]["booked_slots"] == 0

    slots_doc_with_past = api_client.get(
        f"/api/v1/doctors/{doc_id}/slots",
        params={"status_filter": "all", "date_from": (date.today() - timedelta(days=2)).isoformat()},
    )
    assert slots_doc_with_past.status_code == 200
    assert slots_doc_with_past.json()["summary"]["booked_slots"] == 0
    assert slots_doc_with_past.json()["summary"]["available_slots"] == 2

    slots_dept = api_client.get(f"/api/v1/departments/{dept_id}/slots")
    assert slots_dept.status_code == 200
    assert len(slots_dept.json()["slots"]) == 2


def test_steps_4_5_6_existing_patient_booking_pdf_and_cancel(api_client: TestClient) -> None:
    # Step 4: Existing patient lookup retrieves allergies & medications
    lookup = api_client.post(
        "/api/v1/patients/lookup",
        json={"phone_number": "+977-98000-00001", "date_of_birth": "1988-05-10"},
    )
    assert lookup.status_code == 200
    pat_data = lookup.json()
    assert pat_data["exists"] is True
    assert pat_data["next_action"] == "use_existing_patient"
    assert "Penicillin" in pat_data["allergy_summary"]
    assert "Amlodipine 5 mg OD" in pat_data["medication_summary"]
    patient_id = pat_data["patient"]["id"]

    # Pick an available Cardiology slot
    slots = api_client.get("/api/v1/doctors/1/slots").json()["slots"]
    slot_id = slots[0]["id"]

    # Step 5: Preview appointment details before final confirmation
    preview = api_client.post(
        "/api/v1/appointments/preview",
        json={
            "patient_id": patient_id,
            "doctor_id": 1,
            "slot_id": slot_id,
            "reason_for_visit": "Chest discomfort on exertion",
        },
    )
    assert preview.status_code == 200
    prev_body = preview.json()
    assert prev_body["ready_to_confirm"] is True
    assert prev_body["doctor"]["full_name"] == "Dr. Ramesh Sharma"
    assert prev_body["consultation_fee_npr"] == 1200.0
    assert "Penicillin" in prev_body["allergy_summary"]

    # Step 6: Must require confirmed=true
    unconfirmed = api_client.post(
        "/api/v1/appointments",
        json={
            "patient_id": patient_id,
            "doctor_id": 1,
            "slot_id": slot_id,
            "reason_for_visit": "Chest discomfort on exertion",
            "confirmed": False,
        },
    )
    assert unconfirmed.status_code == 400

    # Confirm booking -> reserves slot + generates PDF
    booked = api_client.post(
        "/api/v1/appointments",
        json={
            "patient_id": patient_id,
            "doctor_id": 1,
            "slot_id": slot_id,
            "reason_for_visit": "Chest discomfort on exertion",
            "confirmed": True,
        },
    )
    assert booked.status_code == 201
    conf = booked.json()
    appt_code = conf["appointment_code"]
    assert conf["confirmation_status"] == "confirmed"
    assert conf["confirmation_pdf_url"] == f"/api/v1/appointments/{appt_code}/confirmation.pdf"

    # Double-booking same slot must fail with 409 Conflict
    dup = api_client.post(
        "/api/v1/appointments",
        json={
            "patient_id": patient_id,
            "doctor_id": 1,
            "slot_id": slot_id,
            "reason_for_visit": "Duplicate attempt",
            "confirmed": True,
        },
    )
    assert dup.status_code == 409

    # Download confirmation PDF
    pdf_resp = api_client.get(conf["confirmation_pdf_url"])
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF-")

    # Cancel releases slot back to available
    cancel_resp = api_client.post(
        f"/api/v1/appointments/{appt_code}/cancel",
        json={"reason": "Patient requested reschedule"},
    )
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["released_slot_status"] == "available"


def test_new_patient_registration_without_email_and_support_endpoints(
    api_client: TestClient,
) -> None:
    # Lookup missing patient
    missing = api_client.post(
        "/api/v1/patients/lookup",
        json={"phone_number": "+977-98000-99999", "date_of_birth": "1994-03-18"},
    )
    assert missing.status_code == 200
    assert missing.json()["exists"] is False
    assert missing.json()["next_action"] == "register_new_patient"

    # Register new patient without email + with allergies & medications
    created = api_client.post(
        "/api/v1/patients",
        json={
            "full_name": "Binita Maharjan",
            "date_of_birth": "1994-03-18",
            "gender": "Female",
            "phone_number": "+977-98000-99999",
            "email": None,
            "address": "Ward 4, Jawalakhel, Lalitpur",
            "blood_group": "B+",
            "existing_conditions": ["Migraine"],
            "known_allergies": "Aspirin / NSAIDs",
            "current_medications": "Propranolol 40 mg OD",
        },
    )
    assert created.status_code == 201
    new_pat = created.json()
    assert new_pat["patient"]["email"] is None
    assert "Aspirin / NSAIDs" in new_pat["allergy_summary"]
    assert "Propranolol 40 mg OD" in new_pat["medication_summary"]

    # Duplicate phone fails with 409 (with or without +977 / hyphens)
    dup_pat = api_client.post(
        "/api/v1/patients",
        json={
            "full_name": "Duplicate Phone",
            "date_of_birth": "1994-03-18",
            "gender": "Female",
            "phone_number": "+977-98000-99999",
            "address": "Ward 4, Lalitpur",
        },
    )
    assert dup_pat.status_code == 409

    dup_no_cc = api_client.post(
        "/api/v1/patients",
        json={
            "full_name": "Duplicate Phone No CC",
            "date_of_birth": "1994-03-18",
            "gender": "Female",
            "phone_number": "9800099999",
            "address": "Ward 4, Lalitpur",
        },
    )
    assert dup_no_cc.status_code == 409

    # Register new patient without +977 prefix -> stored canonically and searchable with/without +977
    created_no_cc = api_client.post(
        "/api/v1/patients",
        json={
            "full_name": "Nabin Poudel",
            "date_of_birth": "1991-07-22",
            "gender": "Male",
            "phone_number": "9800088888",
            "address": "Ward 12, Patan, Lalitpur",
        },
    )
    assert created_no_cc.status_code == 201
    assert created_no_cc.json()["patient"]["phone_number"] == "+977-98000-88888"

    for fmt in ("9800088888", "+977-98000-88888"):
        res_fmt = api_client.post(
            "/api/v1/patients/lookup",
            json={"phone_number": fmt, "dob": "1991-07-22"},
        )
        assert res_fmt.status_code == 200
        assert res_fmt.json()["exists"] is True
        assert res_fmt.json()["patient"]["full_name"] == "Nabin Poudel"

    # Health packages endpoint
    pkgs = api_client.get("/api/v1/health-packages")
    assert pkgs.status_code == 200
    assert pkgs.json()["total"] == 1
    assert pkgs.json()["items"][0]["price_npr"] == 8500.0

    # Lab report SID + password lookup
    lab_ok = api_client.post(
        "/api/v1/lab-reports/lookup",
        json={"sample_id": "SID-2026-00001", "password": "NMC-654321"},
    )
    assert lab_ok.status_code == 200
    assert lab_ok.json()["test_name"] == "Fasting Lipid Profile"

    lab_bad_pw = api_client.post(
        "/api/v1/lab-reports/lookup",
        json={"sample_id": "SID-2026-00001", "password": "WRONG-PASSWORD"},
    )
    assert lab_bad_pw.status_code == 401


def test_nepali_symptom_triage_routing(api_client: TestClient) -> None:
    cases = [
        ("mero ghuda dukhxa", "Orthopaedic Surgery", "ghuda dukhxa"),
        ("mero ghuda ekdam dukhcha", "Orthopaedic Surgery", "ghuda dukhxa"),
        ("malai pet gududud hunxa", "Gastroenterology, Hepatology and Endoscopy", "pet gududud hunxa"),
        ("pet gudgud huncha", "Gastroenterology, Hepatology and Endoscopy", "pet gudgud hunxa"),
        ("malai chhati dukhxa", "Cardiology", "chhati dukhxa"),
        ("घुँडा दुख्छ", "Orthopaedic Surgery", "घुँडा दुख्छ"),
    ]
    for symptom_text, expected_dept, expected_kw in cases:
        res = api_client.post(
            "/api/v1/triage/recommend",
            json={"symptoms": symptom_text},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["matched_by"] == "symptom_triage"
        assert body["recommended_department"]["name"] == expected_dept
        assert expected_kw in body["matched_symptoms"]


def test_match_department_avoids_substring_collisions() -> None:
    dept_names = [
        "Anesthesia and Pain Management",
        "Cardio Vascular and Thoracic Surgery",
        "Cardiology",
        "Dentistry",
        "Dermato-Venereology & Cosmetology",
        "ENT-Head and Neck Surgery",
        "Gastroenterology, Hepatology and Endoscopy",
        "Internal Medicine and Endocrinology",
        "Nephrology & Kidney Transplantation",
        "Neurology",
        "Obstetrics and Gynaecology",
        "Ophthalmology",
        "Orthopaedic Surgery",
        "Paediatric Cataract Surgery",
        "Paediatrics",
        "Psychiatry and Clinical Psychology",
        "Pulmonary, Critical Care & Sleep Medicine",
        "Urology and Kidney Transplantation",
    ]
    depts = [Department(name=name, is_active=True) for name in dept_names]

    assert _match_department("Gastroenterology", depts).name == "Gastroenterology, Hepatology and Endoscopy"
    assert _match_department("ENT", depts).name == "ENT-Head and Neck Surgery"
    assert _match_department("Urology", depts).name == "Urology and Kidney Transplantation"
    assert _match_department("Nephrology", depts).name == "Nephrology & Kidney Transplantation"
    assert _match_department("Neurology", depts).name == "Neurology"
    assert _match_department("Orthopedics", depts).name == "Orthopaedic Surgery"
    assert _match_department("Pediatrics", depts).name == "Paediatrics"
    assert _match_department("Cardiology", depts).name == "Cardiology"
    assert _match_department("Dermatology", depts).name == "Dermato-Venereology & Cosmetology"
    assert _match_department("Gynecology", depts).name == "Obstetrics and Gynaecology"
    assert _match_department("Pulmonology", depts).name == "Pulmonary, Critical Care & Sleep Medicine"
    assert _match_department("Psychiatry", depts).name == "Psychiatry and Clinical Psychology"
    assert _match_department("General Medicine", depts).name == "Internal Medicine and Endocrinology"


def test_auto_assign_least_used_doctor_when_doctor_and_department_omitted(tmp_path: Path) -> None:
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
    marker = "TEST_AUTO_ASSIGN"
    day_1 = date.today() + timedelta(days=3)
    day_2 = date.today() + timedelta(days=4)
    day_3 = date.today() + timedelta(days=5)

    with SessionLocal() as db:
        dept_card = Department(
            department_code="NMC-DEPT-101",
            name="Cardiology",
            description="Heart care.",
            is_active=True,
            data_source=marker,
        )
        dept_neuro = Department(
            department_code="NMC-DEPT-102",
            name="Neurology",
            description="Brain & nerve care.",
            is_active=True,
            data_source=marker,
        )
        dept_ortho = Department(
            department_code="NMC-DEPT-103",
            name="Orthopaedic Surgery",
            description="Bone & joint care.",
            is_active=True,
            data_source=marker,
        )
        db.add_all([dept_card, dept_neuro, dept_ortho])
        db.flush()

        doc_a = Doctor(
            doctor_code="NMC-DOC-101",
            full_name="Dr. Busy Cardiologist",
            department_id=dept_card.id,
            specialization="Cardiology",
            qualification="MBBS, MD, DM",
            years_of_experience=15,
            consultation_fee_npr=Decimal("1200.00"),
            currency="NPR",
            is_active=True,
            data_source=marker,
        )
        doc_a2 = Doctor(
            doctor_code="NMC-DOC-102",
            full_name="Dr. Free Cardiologist",
            department_id=dept_card.id,
            specialization="Cardiology",
            qualification="MBBS, MD, DM",
            years_of_experience=7,
            consultation_fee_npr=Decimal("1000.00"),
            currency="NPR",
            is_active=True,
            data_source=marker,
        )
        doc_b = Doctor(
            doctor_code="NMC-DOC-103",
            full_name="Dr. Least Used Neurologist",
            department_id=dept_neuro.id,
            specialization="Neurology",
            qualification="MBBS, MD, DM",
            years_of_experience=10,
            consultation_fee_npr=Decimal("1100.00"),
            currency="NPR",
            is_active=True,
            data_source=marker,
        )
        doc_c = Doctor(
            doctor_code="NMC-DOC-104",
            full_name="Dr. Unavailable Orthopedist",
            department_id=dept_ortho.id,
            specialization="Orthopaedics",
            qualification="MBBS, MS",
            years_of_experience=8,
            consultation_fee_npr=Decimal("950.00"),
            currency="NPR",
            is_active=True,
            data_source=marker,
        )
        db.add_all([doc_a, doc_a2, doc_b, doc_c])
        db.flush()

        patient = Patient(
            patient_code="PAT-1001",
            full_name="Suman Thapa",
            date_of_birth=date(1992, 4, 15),
            gender="Male",
            phone_number="+977-98000-11111",
            address="Lalitpur",
            blood_group="O+",
            registration_date=date.today() - timedelta(days=5),
            registration_type="returning",
            data_source=marker,
        )
        db.add(patient)
        db.flush()

        schedules = []
        for idx, (doc, d_day) in enumerate(
            [
                (doc_a, day_1),
                (doc_b, day_1),
                (doc_c, day_1),
                (doc_a, day_2),
                (doc_a2, day_2),
                (doc_a, day_3),
                (doc_b, day_3),
            ],
            start=1,
        ):
            sc = DoctorSchedule(
                schedule_code=f"SCH-A{idx:03d}",
                doctor_id=doc.id,
                department_id=doc.department_id,
                day_of_week=d_day.weekday(),
                day_name=d_day.strftime("%A"),
                session_type="morning",
                opd_start_time=time(9, 0),
                opd_end_time=time(12, 0),
                slot_duration_minutes=30,
                is_working_day=True,
                is_reduced_hours=False,
                effective_from=day_1 - timedelta(days=2),
                effective_to=day_3 + timedelta(days=2),
                data_source=marker,
            )
            db.add(sc)
            db.flush()
            schedules.append((sc, doc, d_day))

        slot_seq = 0

        def _add_slot(sc: DoctorSchedule, doc: Doctor, d_day: date, hour: int, st: str) -> AppointmentSlot:
            nonlocal slot_seq
            slot_seq += 1
            sl = AppointmentSlot(
                slot_code=f"SLT-A{slot_seq:04d}",
                schedule_id=sc.id,
                doctor_id=doc.id,
                department_id=doc.department_id,
                slot_date=d_day,
                start_time=time(hour, 0),
                end_time=time(hour, 30),
                session_type="morning",
                slot_duration_minutes=30,
                status=st,
                data_source=marker,
            )
            db.add(sl)
            db.flush()
            return sl

        # Day 1: doc_a has 2 booked + 2 avail; doc_b has 0 booked + 2 avail; doc_c has 0 booked + 0 avail
        _add_slot(schedules[0][0], doc_a, day_1, 9, "booked")
        _add_slot(schedules[0][0], doc_a, day_1, 10, "booked")
        _add_slot(schedules[0][0], doc_a, day_1, 11, "available")
        _add_slot(schedules[0][0], doc_a, day_1, 12, "available")
        _add_slot(schedules[1][0], doc_b, day_1, 9, "available")
        _add_slot(schedules[1][0], doc_b, day_1, 10, "available")
        _add_slot(schedules[2][0], doc_c, day_1, 9, "unavailable")

        # Day 2 (for Cardiology department-only check): doc_a has 2 booked + 1 avail; doc_a2 has 0 booked + 2 avail
        _add_slot(schedules[3][0], doc_a, day_2, 9, "booked")
        _add_slot(schedules[3][0], doc_a, day_2, 10, "booked")
        _add_slot(schedules[3][0], doc_a, day_2, 11, "available")
        _add_slot(schedules[4][0], doc_a2, day_2, 9, "available")
        _add_slot(schedules[4][0], doc_a2, day_2, 10, "available")

        # Day 3 (cancelled appointment does not count as used):
        # doc_a has 1 confirmed appointment + 1 avail; doc_b has 1 cancelled appointment + 1 avail
        sl_confirmed = _add_slot(schedules[5][0], doc_a, day_3, 9, "booked")
        _add_slot(schedules[5][0], doc_a, day_3, 10, "available")
        sl_cancelled = _add_slot(schedules[6][0], doc_b, day_3, 9, "available")
        _add_slot(schedules[6][0], doc_b, day_3, 10, "available")

        db.add_all(
            [
                Appointment(
                    appointment_code="APT-A901",
                    patient_id=patient.id,
                    doctor_id=doc_a.id,
                    department_id=doc_a.department_id,
                    slot_id=sl_confirmed.id,
                    appointment_date=day_3,
                    appointment_time=time(9, 0),
                    reason_for_visit="Follow up",
                    booking_status="confirmed",
                    booking_channel="website",
                    booking_timestamp=datetime.now(),
                    confirmation_status="confirmed",
                    data_source=marker,
                ),
                Appointment(
                    appointment_code="APT-A902",
                    patient_id=patient.id,
                    doctor_id=doc_b.id,
                    department_id=doc_b.department_id,
                    slot_id=sl_cancelled.id,
                    appointment_date=day_3,
                    appointment_time=time(9, 0),
                    reason_for_visit="Cancelled visit",
                    booking_status="cancelled",
                    booking_channel="website",
                    booking_timestamp=datetime.now(),
                    confirmation_status="cancelled",
                    data_source=marker,
                ),
            ]
        )
        db.commit()
        patient_id = patient.id

    app = create_app(engine=engine, confirmations_dir=tmp_path / "confirmations")
    with TestClient(app) as client:
        # Scenario 1: Neither doctor nor department provided -> preview & book least-used doctor (doc_b)
        prev = client.post(
            "/api/v1/appointments/preview",
            json={
                "patient_id": patient_id,
                "appointment_date": day_1.isoformat(),
                "reason_for_visit": "General consultation",
            },
        )
        assert prev.status_code == 200
        prev_body = prev.json()
        assert prev_body["auto_assigned"] is True
        assert prev_body["doctor"]["full_name"] == "Dr. Least Used Neurologist"
        assert "least-used doctor" in (prev_body["assignment_note"] or "").lower()

        booked_1 = client.post(
            "/api/v1/appointments",
            json={
                "patient_id": patient_id,
                "appointment_date": day_1.isoformat(),
                "reason_for_visit": "General consultation",
                "confirmed": True,
            },
        )
        assert booked_1.status_code == 201
        b1_body = booked_1.json()
        assert b1_body["auto_assigned"] is True
        assert b1_body["doctor"]["full_name"] == "Dr. Least Used Neurologist"
        assert Path(b1_body["confirmation_pdf_path"]).is_file()
        assert client.get(b1_body["confirmation_pdf_url"]).status_code == 200

        # Booking a 2nd appointment on day_1: doc_b (1 used) is still less used than doc_a (2 used)
        booked_2 = client.post(
            "/api/v1/appointments",
            json={
                "patient_id": patient_id,
                "appointment_date": day_1.isoformat(),
                "reason_for_visit": "Second consult",
                "confirmed": True,
            },
        )
        assert booked_2.status_code == 201
        assert booked_2.json()["doctor"]["full_name"] == "Dr. Least Used Neurologist"

        # Scenario 2: Department provided ("Cardiology"), doctor omitted -> picks least-used doc_a2
        dept_booked = client.post(
            "/api/v1/appointments",
            json={
                "patient_id": patient_id,
                "department_name": "Cardiology",
                "appointment_date": day_2.isoformat(),
                "reason_for_visit": "Heart checkup",
                "confirmed": True,
            },
        )
        assert dept_booked.status_code == 201
        assert dept_booked.json()["auto_assigned"] is True
        assert dept_booked.json()["doctor"]["full_name"] == "Dr. Free Cardiologist"

        # Scenario 3: Cancelled appointment on day_3 does not count as used -> picks doc_b (0 active) over doc_a (1 active)
        cancel_check = client.post(
            "/api/v1/appointments",
            json={
                "patient_id": patient_id,
                "appointment_date": day_3.isoformat(),
                "reason_for_visit": "Routine check",
                "confirmed": True,
            },
        )
        assert cancel_check.status_code == 201
        assert cancel_check.json()["auto_assigned"] is True
        assert cancel_check.json()["doctor"]["full_name"] == "Dr. Least Used Neurologist"

    engine.dispose()


def test_patient_lookup_requires_phone_and_dob(api_client: TestClient) -> None:
    # Missing date_of_birth -> 422
    no_dob = api_client.post(
        "/api/v1/patients/lookup",
        json={"phone_number": "+977-98000-00001"},
    )
    assert no_dob.status_code == 422

    # Missing phone_number -> 422
    no_phone = api_client.post(
        "/api/v1/patients/lookup",
        json={"date_of_birth": "1988-05-10"},
    )
    assert no_phone.status_code == 422

    # Right phone, wrong DOB -> exists=False (does not leak existing patient)
    wrong_dob = api_client.post(
        "/api/v1/patients/lookup",
        json={"phone_number": "+977-98000-00001", "date_of_birth": "1999-01-01"},
    )
    assert wrong_dob.status_code == 200
    assert wrong_dob.json()["exists"] is False
    assert wrong_dob.json()["patient"] is None
    assert wrong_dob.json()["next_action"] == "register_new_patient"

    # Right phone + right date_of_birth -> exists=True
    match_res = api_client.post(
        "/api/v1/patients/lookup",
        json={"phone_number": "+977-98000-00001", "date_of_birth": "1988-05-10"},
    )
    assert match_res.status_code == 200
    assert match_res.json()["exists"] is True
    assert match_res.json()["patient"]["full_name"] == "Aarav Shrestha"
    assert "Penicillin" in match_res.json()["allergy_summary"]

    # Accepts 'dob' alias as well
    alias_res = api_client.post(
        "/api/v1/patients/lookup",
        json={"phone_number": "+977-98000-00001", "dob": "1988-05-10"},
    )
    assert alias_res.status_code == 200
    assert alias_res.json()["exists"] is True
    assert alias_res.json()["patient"]["full_name"] == "Aarav Shrestha"

    # +977, hyphens, spaces, and leading 0 are optional in lookup
    for phone_variant in (
        "9800000001",
        "98000-00001",
        "98000 00001",
        "+9779800000001",
        "977 98000 00001",
        "09800000001",
    ):
        var_res = api_client.post(
            "/api/v1/patients/lookup",
            json={"phone_number": phone_variant, "dob": "1988-05-10"},
        )
        assert var_res.status_code == 200
        assert var_res.json()["exists"] is True
        assert var_res.json()["patient"]["full_name"] == "Aarav Shrestha"

    # Empty or blank input -> 422
    assert api_client.post("/api/v1/patients/lookup", json={}).status_code == 422
    assert (
        api_client.post("/api/v1/patients/lookup", json={"patient_code": "   "}).status_code
        == 422
    )

    # Lookup by patient_code (exact & case-insensitive) -> exists=True
    for pcode in ("PAT-0001", "pat-0001"):
        code_res = api_client.post(
            "/api/v1/patients/lookup",
            json={"patient_code": pcode},
        )
        assert code_res.status_code == 200
        assert code_res.json()["exists"] is True
        assert code_res.json()["patient"]["full_name"] == "Aarav Shrestha"
        assert "Penicillin" in code_res.json()["allergy_summary"]

    # Unknown patient_code -> exists=False
    unknown_code = api_client.post(
        "/api/v1/patients/lookup",
        json={"patient_code": "PAT-9999"},
    )
    assert unknown_code.status_code == 200
    assert unknown_code.json()["exists"] is False
    assert unknown_code.json()["next_action"] == "register_new_patient"


def test_triage_only_recommends_doctors_and_departments_with_available_slots(tmp_path: Path) -> None:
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
    marker = "TEST_BOOKABLE_ONLY"
    day_1 = date.today() + timedelta(days=2)
    empty_day = date.today() + timedelta(days=10)

    with SessionLocal() as db:
        dept_card = Department(
            department_code="NMC-DEPT-201",
            name="Cardiology",
            description="Heart care.",
            is_active=True,
            data_source=marker,
        )
        dept_derm = Department(
            department_code="NMC-DEPT-202",
            name="Dermatology",
            description="Skin care (all booked out).",
            is_active=True,
            data_source=marker,
        )
        dept_gm = Department(
            department_code="NMC-DEPT-203",
            name="Internal Medicine",
            description="General outpatient care.",
            is_active=True,
            data_source=marker,
        )
        db.add_all([dept_card, dept_derm, dept_gm])
        db.flush()

        doc_card_avail = Doctor(
            doctor_code="NMC-DOC-201",
            full_name="Dr. Available Cardio",
            department_id=dept_card.id,
            specialization="Cardiology",
            qualification="MBBS, MD, DM",
            years_of_experience=12,
            consultation_fee_npr=Decimal("1200.00"),
            currency="NPR",
            is_active=True,
            data_source=marker,
        )
        doc_card_booked = Doctor(
            doctor_code="NMC-DOC-202",
            full_name="Dr. Fully Booked Cardio",
            department_id=dept_card.id,
            specialization="Cardiology",
            qualification="MBBS, MD, DM",
            years_of_experience=20,
            consultation_fee_npr=Decimal("1500.00"),
            currency="NPR",
            is_active=True,
            data_source=marker,
        )
        doc_derm_none = Doctor(
            doctor_code="NMC-DOC-203",
            full_name="Dr. No Slots Derm",
            department_id=dept_derm.id,
            specialization="Dermatology",
            qualification="MBBS, MD",
            years_of_experience=10,
            consultation_fee_npr=Decimal("900.00"),
            currency="NPR",
            is_active=True,
            data_source=marker,
        )
        doc_gm_avail = Doctor(
            doctor_code="NMC-DOC-204",
            full_name="Dr. Available General",
            department_id=dept_gm.id,
            specialization="Internal Medicine",
            qualification="MBBS, MD",
            years_of_experience=9,
            consultation_fee_npr=Decimal("800.00"),
            currency="NPR",
            is_active=True,
            data_source=marker,
        )
        db.add_all([doc_card_avail, doc_card_booked, doc_derm_none, doc_gm_avail])
        db.flush()

        db.add(
            SymptomDepartmentMapping(
                mapping_code="SYM-201",
                symptom_keyword="skin rash",
                department_id=dept_derm.id,
                priority_weight=10,
                notes="[SYNTHETIC DEMO RECORD] Derm triage",
                data_source=marker,
            )
        )

        for idx, doc in enumerate(
            [doc_card_avail, doc_card_booked, doc_derm_none, doc_gm_avail], start=1
        ):
            sc = DoctorSchedule(
                schedule_code=f"SCH-B{idx:03d}",
                doctor_id=doc.id,
                department_id=doc.department_id,
                day_of_week=day_1.weekday(),
                day_name=day_1.strftime("%A"),
                session_type="morning",
                opd_start_time=time(9, 0),
                opd_end_time=time(11, 0),
                slot_duration_minutes=30,
                is_working_day=True,
                is_reduced_hours=False,
                effective_from=day_1 - timedelta(days=1),
                effective_to=day_1 + timedelta(days=1),
                data_source=marker,
            )
            db.add(sc)
            db.flush()

            sl_status = "available" if doc in (doc_card_avail, doc_gm_avail) else "booked"
            db.add(
                AppointmentSlot(
                    slot_code=f"SLT-B{idx:04d}",
                    schedule_id=sc.id,
                    doctor_id=doc.id,
                    department_id=doc.department_id,
                    slot_date=day_1,
                    start_time=time(9, 0),
                    end_time=time(9, 30),
                    session_type="morning",
                    slot_duration_minutes=30,
                    status=sl_status,
                    data_source=marker,
                )
            )
        db.commit()

    app = create_app(engine=engine, confirmations_dir=tmp_path / "confirmations")
    with TestClient(app) as client:
        # 1. Department triage excludes doctors with 0 available slots (even if more experienced)
        res_dept = client.post("/api/v1/triage/recommend", json={"department_name": "Cardiology"})
        assert res_dept.status_code == 200
        dept_docs = res_dept.json()["recommended_doctors"]
        assert len(dept_docs) == 1
        assert dept_docs[0]["doctor"]["full_name"] == "Dr. Available Cardio"
        assert dept_docs[0]["upcoming_available_count"] > 0
        assert dept_docs[0]["next_available_slot"] is not None

        # 2. Department with 0 available slots is NOT recommended
        res_no_dept = client.post("/api/v1/triage/recommend", json={"department_name": "Dermatology"})
        assert res_no_dept.status_code == 200
        assert res_no_dept.json()["recommended_department"] is None
        assert res_no_dept.json()["recommended_doctors"] == []

        # 3. Doctor with 0 available slots is NOT recommended
        res_no_doc = client.post(
            "/api/v1/triage/recommend", json={"doctor_name": "Dr. Fully Booked Cardio"}
        )
        assert res_no_doc.status_code == 200
        assert res_no_doc.json()["recommended_department"] is None
        assert res_no_doc.json()["recommended_doctors"] == []

        # 4. Symptom triage skips departments without available slots (Dermatology) and uses bookable fallback
        res_sym = client.post("/api/v1/triage/recommend", json={"symptoms": "skin rash"})
        assert res_sym.status_code == 200
        assert res_sym.json()["recommended_department"]["name"] == "Internal Medicine"
        assert res_sym.json()["recommended_doctors"][0]["doctor"]["full_name"] == "Dr. Available General"
        assert res_sym.json()["recommended_doctors"][0]["upcoming_available_count"] > 0

        # 5. Preferred date with zero available slots returns no recommendations
        res_empty_date = client.post(
            "/api/v1/triage/recommend",
            json={"symptoms": "skin rash", "preferred_date": empty_day.isoformat()},
        )
        assert res_empty_date.status_code == 200
        assert res_empty_date.json()["recommended_department"] is None
        assert res_empty_date.json()["recommended_doctors"] == []

    engine.dispose()


def test_update_appointment_reschedule_metadata_and_auto_assign(api_client: TestClient) -> None:
    lookup = api_client.post(
        "/api/v1/patients/lookup",
        json={"phone_number": "9800000001", "date_of_birth": "1988-05-10"},
    )
    assert lookup.status_code == 200
    patient_id = lookup.json()["patient"]["id"]

    card_slots = api_client.get("/api/v1/doctors/1/slots").json()["slots"]
    neuro_slots = api_client.get("/api/v1/doctors/2/slots").json()["slots"]
    slot_card_1 = card_slots[0]["id"]
    slot_card_2 = card_slots[1]["id"]
    slot_neuro_1 = neuro_slots[0]["id"]

    # Create primary appointment on slot_card_1 and a second appointment occupying slot_card_2
    b1 = api_client.post(
        "/api/v1/appointments",
        json={
            "patient_id": patient_id,
            "doctor_id": 1,
            "slot_id": slot_card_1,
            "reason_for_visit": "Initial checkup",
            "confirmed": True,
        },
    )
    assert b1.status_code == 201
    appt_code = b1.json()["appointment_code"]

    b2 = api_client.post(
        "/api/v1/appointments",
        json={
            "patient_id": patient_id,
            "doctor_id": 1,
            "slot_id": slot_card_2,
            "reason_for_visit": "Other occupied slot",
            "confirmed": True,
        },
    )
    assert b2.status_code == 201

    # 1. Metadata-only update (including same slot_id) preserves slot and regenerates PDF
    meta_res = api_client.patch(
        f"/api/v1/appointments/{appt_code}",
        json={
            "slot_id": slot_card_1,
            "reason_for_visit": "Updated chest tightness",
            "booking_channel": "website",
        },
    )
    assert meta_res.status_code == 200
    meta_body = meta_res.json()
    assert meta_body["slot_id"] == slot_card_1
    assert meta_body["reason_for_visit"] == "Updated chest tightness"
    assert meta_body["booking_channel"] == "website"
    assert meta_body["auto_assigned"] is False
    pdf_resp = api_client.get(meta_body["confirmation_pdf_url"])
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF-")

    # 2. Rescheduling into an occupied slot returns 409 Conflict
    conflict_res = api_client.patch(
        f"/api/v1/appointments/{appt_code}",
        json={"slot_id": slot_card_2},
    )
    assert conflict_res.status_code == 409

    # 3. Explicit reschedule to Neurology slot releases slot_card_1 back to available
    resched_res = api_client.patch(
        f"/api/v1/appointments/{appt_code}",
        json={"slot_id": slot_neuro_1},
    )
    assert resched_res.status_code == 200
    resched_body = resched_res.json()
    assert resched_body["slot_id"] == slot_neuro_1
    assert resched_body["doctor"]["full_name"] == "Dr. Sita Adhikari"
    assert resched_body["department"]["name"] == "Neurology"

    card_after = api_client.get("/api/v1/doctors/1/slots").json()["slots"]
    slot_1_after = next(s for s in card_after if s["id"] == slot_card_1)
    assert slot_1_after["status"] == "available"

    # 4. Auto-assign reschedule by department_name only releases slot_neuro_1 back to available
    auto_res = api_client.patch(
        f"/api/v1/appointments/{appt_code}",
        json={"department_name": "Orthopaedic Surgery"},
    )
    assert auto_res.status_code == 200
    auto_body = auto_res.json()
    assert auto_body["auto_assigned"] is True
    assert auto_body["department"]["name"] == "Orthopaedic Surgery"
    assert auto_body["doctor"]["full_name"] == "Dr. Bikram Gurung"

    neuro_after = api_client.get("/api/v1/doctors/2/slots").json()["slots"]
    assert neuro_after[0]["status"] == "available"

    # 5. Error validations: empty body -> 422, missing code -> 404, completed -> 400, cancelled -> 400
    assert api_client.patch(f"/api/v1/appointments/{appt_code}", json={}).status_code == 422
    assert (
        api_client.patch(
            "/api/v1/appointments/APT-99999", json={"reason_for_visit": "Check"}
        ).status_code
        == 404
    )
    assert (
        api_client.patch(
            "/api/v1/appointments/APT-00001", json={"reason_for_visit": "Cannot edit completed"}
        ).status_code
        == 400
    )

    cancel_res = api_client.post(
        f"/api/v1/appointments/{appt_code}/cancel",
        json={"reason": "Closing test booking"},
    )
    assert cancel_res.status_code == 200
    assert (
        api_client.patch(
            f"/api/v1/appointments/{appt_code}",
            json={"reason_for_visit": "Cannot edit cancelled"},
        ).status_code
        == 400
    )


def test_triage_returns_department_lists_for_user_selection(
    api_client: TestClient, tmp_path: Path
) -> None:
    expected_available = [
        "Cardiology",
        "Gastroenterology, Hepatology and Endoscopy",
        "Neurology",
        "Orthopaedic Surgery",
    ]

    # 1. Single-symptom triage returns ranked recommended_departments and full available_departments
    res_single = api_client.post(
        "/api/v1/triage/recommend",
        json={"symptoms": "I have chest pain"},
    )
    assert res_single.status_code == 200
    b_single = res_single.json()
    assert [d["name"] for d in b_single["recommended_departments"]] == ["Cardiology"]
    assert b_single["recommended_departments"][0] == b_single["recommended_department"]
    assert [d["name"] for d in b_single["available_departments"]] == expected_available
    assert all(
        d["available_future_slots"] > 0 and d["active_doctor_count"] > 0
        for d in b_single["available_departments"]
    )

    # 2. Multi-symptom triage returns all matching departments ranked in recommended_departments
    res_multi = api_client.post(
        "/api/v1/triage/recommend",
        json={"symptoms": "I have chest pain and migraine"},
    )
    assert res_multi.status_code == 200
    b_multi = res_multi.json()
    rec_names = [d["name"] for d in b_multi["recommended_departments"]]
    assert rec_names == ["Cardiology", "Neurology"]
    assert b_multi["recommended_department"] == b_multi["recommended_departments"][0]
    assert set(b_multi["matched_symptoms"]) >= {"chest pain", "migraine"}
    assert [d["name"] for d in b_multi["available_departments"]] == expected_available

    # 3. Direct doctor_preference & department_preference populate recommended_departments and available_departments
    res_doc = api_client.post("/api/v1/triage/recommend", json={"doctor_name": "Dr. Sharma"})
    assert res_doc.status_code == 200
    assert [d["name"] for d in res_doc.json()["recommended_departments"]] == ["Cardiology"]
    assert [d["name"] for d in res_doc.json()["available_departments"]] == expected_available

    res_dept = api_client.post("/api/v1/triage/recommend", json={"department_name": "cardiologist"})
    assert res_dept.status_code == 200
    assert [d["name"] for d in res_dept.json()["recommended_departments"]] == ["Cardiology"]
    assert [d["name"] for d in res_dept.json()["available_departments"]] == expected_available

    # 4. Unmatched doctor or department still returns available_departments so the user can choose
    res_miss_dept = api_client.post(
        "/api/v1/triage/recommend", json={"department_name": "Ophthalmology"}
    )
    assert res_miss_dept.status_code == 200
    assert res_miss_dept.json()["recommended_department"] is None
    assert res_miss_dept.json()["recommended_departments"] == []
    assert [d["name"] for d in res_miss_dept.json()["available_departments"]] == expected_available

    res_miss_doc = api_client.post(
        "/api/v1/triage/recommend", json={"doctor_name": "Dr. Nonexistent"}
    )
    assert res_miss_doc.status_code == 200
    assert res_miss_doc.json()["recommended_department"] is None
    assert res_miss_doc.json()["recommended_departments"] == []
    assert [d["name"] for d in res_miss_doc.json()["available_departments"]] == expected_available

    # 5. Isolated fixture with multiple prefix matches & a 0-slot department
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
    marker = "TEST_TRIAGE_LISTS"
    day_1 = date.today() + timedelta(days=2)
    empty_day = date.today() + timedelta(days=12)

    with SessionLocal() as db:
        dept_card = Department(
            department_code="NMC-DEPT-301",
            name="Cardiology",
            description="Heart care.",
            is_active=True,
            data_source=marker,
        )
        dept_cvts = Department(
            department_code="NMC-DEPT-302",
            name="Cardio Vascular and Thoracic Surgery",
            description="Cardiac surgery.",
            is_active=True,
            data_source=marker,
        )
        dept_derm = Department(
            department_code="NMC-DEPT-303",
            name="Dermatology",
            description="Skin care (0 slots).",
            is_active=True,
            data_source=marker,
        )
        db.add_all([dept_card, dept_cvts, dept_derm])
        db.flush()

        doc_card = Doctor(
            doctor_code="NMC-DOC-301",
            full_name="Dr. Cardio One",
            department_id=dept_card.id,
            specialization="Cardiology",
            qualification="MBBS, MD, DM",
            years_of_experience=12,
            consultation_fee_npr=Decimal("1200.00"),
            currency="NPR",
            is_active=True,
            data_source=marker,
        )
        doc_cvts = Doctor(
            doctor_code="NMC-DOC-302",
            full_name="Dr. CVTS One",
            department_id=dept_cvts.id,
            specialization="Cardiothoracic Surgery",
            qualification="MBBS, MS, MCh",
            years_of_experience=15,
            consultation_fee_npr=Decimal("1500.00"),
            currency="NPR",
            is_active=True,
            data_source=marker,
        )
        doc_derm = Doctor(
            doctor_code="NMC-DOC-303",
            full_name="Dr. Derm Zero",
            department_id=dept_derm.id,
            specialization="Dermatology",
            qualification="MBBS, MD",
            years_of_experience=8,
            consultation_fee_npr=Decimal("900.00"),
            currency="NPR",
            is_active=True,
            data_source=marker,
        )
        db.add_all([doc_card, doc_cvts, doc_derm])
        db.flush()

        for idx, (doc, sl_status) in enumerate(
            [(doc_card, "available"), (doc_cvts, "available"), (doc_derm, "booked")],
            start=1,
        ):
            sc = DoctorSchedule(
                schedule_code=f"SCH-T{idx:03d}",
                doctor_id=doc.id,
                department_id=doc.department_id,
                day_of_week=day_1.weekday(),
                day_name=day_1.strftime("%A"),
                session_type="morning",
                opd_start_time=time(9, 0),
                opd_end_time=time(11, 0),
                slot_duration_minutes=30,
                is_working_day=True,
                is_reduced_hours=False,
                effective_from=day_1 - timedelta(days=1),
                effective_to=day_1 + timedelta(days=1),
                data_source=marker,
            )
            db.add(sc)
            db.flush()
            db.add(
                AppointmentSlot(
                    slot_code=f"SLT-T{idx:04d}",
                    schedule_id=sc.id,
                    doctor_id=doc.id,
                    department_id=doc.department_id,
                    slot_date=day_1,
                    start_time=time(9, 0),
                    end_time=time(9, 30),
                    session_type="morning",
                    slot_duration_minutes=30,
                    status=sl_status,
                    data_source=marker,
                )
            )
        db.commit()

    app = create_app(engine=engine, confirmations_dir=tmp_path / "confirmations")
    with TestClient(app) as client:
        # Prefix match returns both matching bookable departments while excluding 0-slot Dermatology
        res_prefix = client.post("/api/v1/triage/recommend", json={"department_name": "cardio"})
        assert res_prefix.status_code == 200
        bp = res_prefix.json()
        assert [d["name"] for d in bp["recommended_departments"]] == [
            "Cardiology",
            "Cardio Vascular and Thoracic Surgery",
        ]
        assert bp["recommended_department"]["name"] == "Cardiology"
        assert [d["name"] for d in bp["available_departments"]] == [
            "Cardio Vascular and Thoracic Surgery",
            "Cardiology",
        ]

        # Requesting 0-slot Dermatology returns empty recommended_departments but lists bookable ones
        res_zero = client.post("/api/v1/triage/recommend", json={"department_name": "Dermatology"})
        assert res_zero.status_code == 200
        bz = res_zero.json()
        assert bz["recommended_department"] is None
        assert bz["recommended_departments"] == []
        assert [d["name"] for d in bz["available_departments"]] == [
            "Cardio Vascular and Thoracic Surgery",
            "Cardiology",
        ]

        # Date with zero available slots returns empty lists for both
        res_empty = client.post(
            "/api/v1/triage/recommend",
            json={"department_name": "Cardiology", "preferred_date": empty_day.isoformat()},
        )
        assert res_empty.status_code == 200
        be = res_empty.json()
        assert be["recommended_department"] is None
        assert be["recommended_departments"] == []
        assert be["available_departments"] == []

    engine.dispose()


def test_patient_registration_requires_valid_basic_information(api_client: TestClient) -> None:
    # 1. Unregistered patient lookup returns required basic fields & actionable guidance
    missing = api_client.post(
        "/api/v1/patients/lookup",
        json={"phone_number": "+977-98000-77777", "date_of_birth": "1995-08-12"},
    )
    assert missing.status_code == 200
    m_body = missing.json()
    assert m_body["exists"] is False
    assert m_body["next_action"] == "register_new_patient"
    assert m_body["required_registration_fields"] == [
        "full_name",
        "date_of_birth",
        "gender",
        "phone_number",
        "address",
    ]
    assert len(m_body["optional_registration_fields"]) > 0
    assert "full_name" in (m_body["message"] or "")

    valid_payload = {
        "full_name": "Sita Basnet",
        "date_of_birth": "1995-08-12",
        "gender": "Female",
        "phone_number": "+977-98000-77777",
        "address": "Ward 3, Pulchowk, Lalitpur",
    }

    # 2. Omitting each required basic field must fail with 422
    for field in ("full_name", "date_of_birth", "gender", "phone_number", "address"):
        incomplete = {k: v for k, v in valid_payload.items() if k != field}
        res = api_client.post("/api/v1/patients", json=incomplete)
        assert res.status_code == 422, f"Expected 422 when omitting {field}"

    # 3. Blank / placeholder / fabricated basic info must fail with 422
    invalid_cases = [
        {"full_name": "   "},
        {"full_name": "Unknown"},
        {"full_name": "Guest"},
        {"full_name": "Patient"},
        {"full_name": "string"},
        {"full_name": "12345"},
        {"address": "   "},
        {"address": "N/A"},
        {"address": "Unknown"},
        {"address": "address"},
        {"phone_number": "      "},
        {"phone_number": "0000000000"},
        {"phone_number": "unknown"},
        {"phone_number": "12345"},
        {"date_of_birth": (date.today() + timedelta(days=1)).isoformat()},
        {"gender": "Unknown"},
        {"email": "not-an-email"},
    ]
    for overrides in invalid_cases:
        bad_payload = {**valid_payload, **overrides}
        res = api_client.post("/api/v1/patients", json=bad_payload)
        assert res.status_code == 422, f"Expected 422 for overrides={overrides}"

    # 4. Valid basic info (testing lowercase gender, dob alias, placeholder email -> None) succeeds
    ok_res = api_client.post(
        "/api/v1/patients",
        json={
            "full_name": "  Sita   Basnet  ",
            "dob": "1995-08-12",
            "gender": "female",
            "phone_number": "9800077777",
            "address": "  Ward 3, Pulchowk, Lalitpur  ",
            "email": "N/A",
        },
    )
    assert ok_res.status_code == 201
    ok_body = ok_res.json()
    assert ok_body["exists"] is True
    assert ok_body["required_registration_fields"] == []
    assert ok_body["patient"]["full_name"] == "Sita Basnet"
    assert ok_body["patient"]["gender"] == "Female"
    assert ok_body["patient"]["phone_number"] == "+977-98000-77777"
    assert ok_body["patient"]["address"] == "Ward 3, Pulchowk, Lalitpur"
    assert ok_body["patient"]["email"] is None
    assert ok_body["medical_histories"] == []
    assert "Sita Basnet" in (ok_body["message"] or "")
    assert "medical_history_notes" in m_body["optional_registration_fields"]

    # 5. OpenAPI schema & registration treat medical_history_notes, current_medications, known_allergies as optional
    openapi = api_client.get("/openapi.json").json()
    pcr_required = set(openapi["components"]["schemas"]["PatientCreateRequest"].get("required", []))
    mhi_required = set(openapi["components"]["schemas"]["MedicalHistoryIn"].get("required", []))
    for opt_field in ("medical_history_notes", "current_medications", "known_allergies"):
        assert opt_field not in pcr_required
    for opt_field in ("notes", "current_medications", "known_allergies"):
        assert opt_field not in mhi_required

    blank_opt_res = api_client.post(
        "/api/v1/patients",
        json={
            "full_name": "Hari Thapa",
            "date_of_birth": "1990-02-10",
            "gender": "Male",
            "phone_number": "+977-98000-77778",
            "address": "Ward 5, Patan, Lalitpur",
            "medical_history_notes": "   ",
            "current_medications": None,
            "known_allergies": "",
        },
    )
    assert blank_opt_res.status_code == 201
    assert blank_opt_res.json()["medical_histories"] == []

    hist_null_res = api_client.post(
        "/api/v1/patients",
        json={
            "full_name": "Gita Lama",
            "date_of_birth": "1992-04-05",
            "gender": "Female",
            "phone_number": "+977-98000-77779",
            "address": "Ward 2, Sanepa, Lalitpur",
            "medical_histories": [
                {
                    "condition_name": "Asthma",
                    "current_medications": None,
                    "known_allergies": None,
                    "notes": None,
                }
            ],
        },
    )
    assert hist_null_res.status_code == 201
    hist_item = hist_null_res.json()["medical_histories"][0]
    assert hist_item["current_medications"] == "None reported"
    assert hist_item["known_allergies"] == "None known"
    assert "[SYNTHETIC DEMO RECORD]" in hist_item["notes"]


def test_department_slots_deduplicate_timings_and_pick_least_occupied_doctor(
    tmp_path: Path,
) -> None:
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
    marker = "TEST_DEDUP_SLOTS"
    day_1 = date.today() + timedelta(days=2)
    day_2 = date.today() + timedelta(days=3)

    with SessionLocal() as db:
        dept = Department(
            department_code="NMC-DEPT-401",
            name="Cardiology",
            description="Heart care.",
            is_active=True,
            data_source=marker,
        )
        db.add(dept)
        db.flush()

        doc_busy = Doctor(
            doctor_code="NMC-DOC-401",
            full_name="Dr. Busy",
            department_id=dept.id,
            specialization="Cardiology",
            qualification="MBBS, MD",
            years_of_experience=14,
            consultation_fee_npr=Decimal("1200.00"),
            currency="NPR",
            is_active=True,
            data_source=marker,
        )
        doc_mod = Doctor(
            doctor_code="NMC-DOC-402",
            full_name="Dr. Moderate",
            department_id=dept.id,
            specialization="Cardiology",
            qualification="MBBS, MD",
            years_of_experience=10,
            consultation_fee_npr=Decimal("1100.00"),
            currency="NPR",
            is_active=True,
            data_source=marker,
        )
        doc_free = Doctor(
            doctor_code="NMC-DOC-403",
            full_name="Dr. Free",
            department_id=dept.id,
            specialization="Cardiology",
            qualification="MBBS, MD",
            years_of_experience=8,
            consultation_fee_npr=Decimal("1000.00"),
            currency="NPR",
            is_active=True,
            data_source=marker,
        )
        doc_inactive = Doctor(
            doctor_code="NMC-DOC-404",
            full_name="Dr. Inactive",
            department_id=dept.id,
            specialization="Cardiology",
            qualification="MBBS, MD",
            years_of_experience=15,
            consultation_fee_npr=Decimal("1300.00"),
            currency="NPR",
            is_active=False,
            data_source=marker,
        )
        db.add_all([doc_busy, doc_mod, doc_free, doc_inactive])
        db.flush()

        patient = Patient(
            patient_code="PAT-4001",
            full_name="Kiran Rai",
            date_of_birth=date(1990, 6, 15),
            gender="Male",
            phone_number="+977-98000-44444",
            address="Kathmandu",
            blood_group="A+",
            registration_date=date.today() - timedelta(days=5),
            registration_type="returning",
            data_source=marker,
        )
        db.add(patient)
        db.flush()

        scheds: dict[tuple[int, date], DoctorSchedule] = {}
        seq_sc = 0
        for d_day in (day_1, day_2):
            for doc in (doc_busy, doc_mod, doc_free, doc_inactive):
                seq_sc += 1
                sc = DoctorSchedule(
                    schedule_code=f"SCH-D{seq_sc:03d}",
                    doctor_id=doc.id,
                    department_id=dept.id,
                    day_of_week=d_day.weekday(),
                    day_name=d_day.strftime("%A"),
                    session_type="morning",
                    opd_start_time=time(9, 0),
                    opd_end_time=time(13, 0),
                    slot_duration_minutes=30,
                    is_working_day=True,
                    is_reduced_hours=False,
                    effective_from=day_1 - timedelta(days=1),
                    effective_to=day_2 + timedelta(days=1),
                    data_source=marker,
                )
                db.add(sc)
                db.flush()
                scheds[(doc.id, d_day)] = sc

        slot_seq = 0

        def _add_slot(doc: Doctor, d_day: date, start_h: int, start_m: int, st: str) -> AppointmentSlot:
            nonlocal slot_seq
            slot_seq += 1
            start_t = time(start_h, start_m)
            end_dt = datetime.combine(d_day, start_t) + timedelta(minutes=30)
            sl = AppointmentSlot(
                slot_code=f"SLT-D{slot_seq:04d}",
                schedule_id=scheds[(doc.id, d_day)].id,
                doctor_id=doc.id,
                department_id=dept.id,
                slot_date=d_day,
                start_time=start_t,
                end_time=end_dt.time(),
                session_type="morning",
                slot_duration_minutes=30,
                status=st,
                data_source=marker,
            )
            db.add(sl)
            db.flush()
            return sl

        # Day 1 occupancy: Dr. Busy (2 booked), Dr. Moderate (1 active appt), Dr. Free (0 active, 1 cancelled)
        _add_slot(doc_busy, day_1, 11, 0, "booked")
        _add_slot(doc_busy, day_1, 11, 30, "booked")
        _add_slot(doc_busy, day_1, 9, 0, "available")
        _add_slot(doc_busy, day_1, 9, 30, "available")

        sl_mod_appt = _add_slot(doc_mod, day_1, 11, 0, "available")
        _add_slot(doc_mod, day_1, 9, 0, "available")
        _add_slot(doc_mod, day_1, 10, 0, "available")

        sl_free_cancelled = _add_slot(doc_free, day_1, 12, 0, "available")
        _add_slot(doc_free, day_1, 9, 0, "available")
        _add_slot(doc_free, day_1, 9, 30, "available")

        _add_slot(doc_inactive, day_1, 9, 0, "available")

        db.add_all(
            [
                Appointment(
                    appointment_code="APT-D401",
                    patient_id=patient.id,
                    doctor_id=doc_mod.id,
                    department_id=dept.id,
                    slot_id=sl_mod_appt.id,
                    appointment_date=day_1,
                    appointment_time=sl_mod_appt.start_time,
                    reason_for_visit="Active check",
                    booking_status="confirmed",
                    booking_channel="website",
                    booking_timestamp=datetime.now(),
                    confirmation_status="confirmed",
                    data_source=marker,
                ),
                Appointment(
                    appointment_code="APT-D402",
                    patient_id=patient.id,
                    doctor_id=doc_free.id,
                    department_id=dept.id,
                    slot_id=sl_free_cancelled.id,
                    appointment_date=day_1,
                    appointment_time=sl_free_cancelled.start_time,
                    reason_for_visit="Cancelled check",
                    booking_status="cancelled",
                    booking_channel="website",
                    booking_timestamp=datetime.now(),
                    confirmation_status="cancelled",
                    data_source=marker,
                ),
            ]
        )

        # Day 2 occupancy reversed: Dr. Busy (0 booked) vs Dr. Free (2 booked)
        _add_slot(doc_busy, day_2, 9, 0, "available")
        _add_slot(doc_free, day_2, 9, 0, "available")
        _add_slot(doc_free, day_2, 11, 0, "booked")
        _add_slot(doc_free, day_2, 11, 30, "booked")

        db.commit()
        dept_id = dept.id

    app = create_app(engine=engine, confirmations_dir=tmp_path / "confirmations")
    with TestClient(app) as client:
        # 1. Day 1 deduplicates overlapping time ranges and picks least-occupied active doctor
        res_d1 = client.get(f"/api/v1/departments/{dept_id}/slots", params={"slot_date": day_1.isoformat()})
        assert res_d1.status_code == 200
        d1_slots = res_d1.json()["slots"]
        d1_timings = [(s["slot_date"], s["start_time"], s["end_time"]) for s in d1_slots]
        assert len(d1_timings) == len(set(d1_timings))
        by_start = {s["start_time"]: s["doctor_name"] for s in d1_slots}
        assert by_start["09:00:00"] == "Dr. Free"
        assert by_start["09:30:00"] == "Dr. Free"
        assert by_start["10:00:00"] == "Dr. Moderate"
        assert "Dr. Inactive" not in by_start.values()
        # 11:00:00 belongs to sl_mod_appt which is linked to an active appointment, so excluded from available
        assert "11:00:00" not in by_start

        # 2. Day 2 evaluates occupancy for Day 2 specifically -> Dr. Busy (0 booked) wins 09:00
        res_d2 = client.get(f"/api/v1/departments/{dept_id}/slots", params={"slot_date": day_2.isoformat()})
        assert res_d2.status_code == 200
        d2_slots = res_d2.json()["slots"]
        assert len(d2_slots) == 1
        assert d2_slots[0]["start_time"] == "09:00:00"
        assert d2_slots[0]["doctor_name"] == "Dr. Busy"

        # 3. Pagination slices deduplicated unique timings cleanly
        res_page = client.get(
            f"/api/v1/departments/{dept_id}/slots",
            params={"slot_date": day_1.isoformat(), "offset": 1, "limit": 2},
        )
        assert res_page.status_code == 200
        page_slots = res_page.json()["slots"]
        assert len(page_slots) == 2
        assert [s["start_time"] for s in page_slots] == ["09:30:00", "10:00:00"]

        # 4. deduplicate_timings=false returns overlapping available slots across doctors
        res_raw = client.get(
            f"/api/v1/departments/{dept_id}/slots",
            params={"slot_date": day_1.isoformat(), "deduplicate_timings": False},
        )
        assert res_raw.status_code == 200
        raw_0900 = [s for s in res_raw.json()["slots"] if s["start_time"] == "09:00:00"]
        assert len(raw_0900) >= 3

        # 5. status_filter=all returns all statuses without deduplication
        res_all = client.get(
            f"/api/v1/departments/{dept_id}/slots",
            params={"slot_date": day_1.isoformat(), "status_filter": "all"},
        )
        assert res_all.status_code == 200
        assert any(s["status"] == "booked" for s in res_all.json()["slots"])

    engine.dispose()


def test_get_appointment_details_by_code_or_patient_code(api_client: TestClient) -> None:
    # 1. Missing parameters or blank parameters return 422 with clear requirement message
    missing_both = api_client.get("/api/v1/appointments")
    assert missing_both.status_code == 422
    assert "at least one of 'appointment_code' or 'patient_code' is required" in missing_both.text.lower()

    blank_code = api_client.get("/api/v1/appointments", params={"appointment_code": "   "})
    assert blank_code.status_code == 422
    assert "at least one of 'appointment_code' or 'patient_code' is required" in blank_code.text.lower()

    blank_pcode = api_client.get("/api/v1/appointments", params={"patient_code": "   "})
    assert blank_pcode.status_code == 422
    assert "at least one of 'appointment_code' or 'patient_code' is required" in blank_pcode.text.lower()

    # Look up existing patient Aarav (who already has past completed APT-00001)
    lookup = api_client.post(
        "/api/v1/patients/lookup",
        json={"phone_number": "+977-98000-00001", "date_of_birth": "1988-05-10"},
    )
    assert lookup.status_code == 200
    patient_id = lookup.json()["patient"]["id"]
    patient_code = lookup.json()["patient"]["patient_code"]

    # 2. Before booking any upcoming appointments, patient_code lookup excludes past APT-00001
    empty_upcoming = api_client.get("/api/v1/appointments", params={"patient_code": patient_code})
    assert empty_upcoming.status_code == 200
    eu_body = empty_upcoming.json()
    assert eu_body["lookup_by"] == "patient_code"
    assert eu_body["total"] == 0
    assert eu_body["appointments"] == []
    assert eu_body["appointment"] is None
    assert eu_body["ticket_download_url"] is None

    # Book two upcoming appointments (Neurology at 10:00 and Cardiology at 09:00) and cancel a third
    card_slots = api_client.get("/api/v1/doctors/1/slots").json()["slots"]
    neuro_slots = api_client.get("/api/v1/doctors/2/slots").json()["slots"]

    b_neuro = api_client.post(
        "/api/v1/appointments",
        json={
            "patient_id": patient_id,
            "doctor_id": 2,
            "slot_id": neuro_slots[0]["id"],
            "reason_for_visit": "Migraine consultation",
            "confirmed": True,
        },
    )
    assert b_neuro.status_code == 201
    code_neuro = b_neuro.json()["appointment_code"]

    b_card = api_client.post(
        "/api/v1/appointments",
        json={
            "patient_id": patient_id,
            "doctor_id": 1,
            "slot_id": card_slots[0]["id"],
            "reason_for_visit": "Chest checkup",
            "confirmed": True,
        },
    )
    assert b_card.status_code == 201
    code_card = b_card.json()["appointment_code"]

    b_cancelled = api_client.post(
        "/api/v1/appointments",
        json={
            "patient_id": patient_id,
            "doctor_id": 1,
            "slot_id": card_slots[1]["id"],
            "reason_for_visit": "To be cancelled",
            "confirmed": True,
        },
    )
    assert b_cancelled.status_code == 201
    code_cancelled = b_cancelled.json()["appointment_code"]
    assert (
        api_client.post(
            f"/api/v1/appointments/{code_cancelled}/cancel",
            json={"reason": "No longer needed"},
        ).status_code
        == 200
    )

    # 3. Lookup by patient_code (case-insensitive) returns only active upcoming appointments chronologically
    res_pat = api_client.get(
        "/api/v1/appointments", params={"patient_code": patient_code.lower()}
    )
    assert res_pat.status_code == 200
    pat_body = res_pat.json()
    assert pat_body["lookup_by"] == "patient_code"
    assert pat_body["total"] == 2
    assert pat_body["appointment"] is None
    assert pat_body["ticket_download_url"] is None
    returned_codes = [a["appointment_code"] for a in pat_body["appointments"]]
    assert returned_codes == [code_card, code_neuro]
    assert "APT-00001" not in returned_codes
    assert code_cancelled not in returned_codes

    for appt_item in pat_body["appointments"]:
        t_url = appt_item["ticket_download_url"]
        assert t_url.endswith(f"/api/v1/appointments/{appt_item['appointment_code']}/confirmation.pdf")
        pdf_dl = api_client.get(t_url)
        assert pdf_dl.status_code == 200
        assert pdf_dl.headers["content-type"] == "application/pdf"
        assert pdf_dl.content.startswith(b"%PDF-")

    # Blank appointment_code with valid patient_code falls back cleanly to patient_code lookup
    res_blank_with_pcode = api_client.get(
        "/api/v1/appointments",
        params={"appointment_code": "   ", "patient_code": patient_code},
    )
    assert res_blank_with_pcode.status_code == 200
    assert res_blank_with_pcode.json()["lookup_by"] == "patient_code"
    assert res_blank_with_pcode.json()["total"] == 2

    # 4. Lookup by appointment_code (case-insensitive) returns full details + ticket_download_url
    res_code = api_client.get(
        "/api/v1/appointments", params={"appointment_code": code_neuro.lower()}
    )
    assert res_code.status_code == 200
    code_body = res_code.json()
    assert code_body["lookup_by"] == "appointment_code"
    assert code_body["total"] == 1
    assert code_body["appointment"]["appointment_code"] == code_neuro
    assert code_body["appointment"]["doctor"]["full_name"] == "Dr. Sita Adhikari"
    assert code_body["ticket_download_url"] == code_body["appointment"]["ticket_download_url"]
    assert len(code_body["appointments"]) == 1
    dl_single = api_client.get(code_body["ticket_download_url"])
    assert dl_single.status_code == 200
    assert dl_single.content.startswith(b"%PDF-")

    # Past appointment can still be fetched explicitly by appointment_code and generates PDF on demand
    res_past = api_client.get("/api/v1/appointments", params={"appointment_code": "APT-00001"})
    assert res_past.status_code == 200
    past_body = res_past.json()
    assert past_body["appointment"]["booking_status"] == "completed"
    dl_past = api_client.get(past_body["ticket_download_url"])
    assert dl_past.status_code == 200
    assert dl_past.content.startswith(b"%PDF-")

    # 5. Path endpoint also includes ticket_download_url
    res_path = api_client.get(f"/api/v1/appointments/{code_card}")
    assert res_path.status_code == 200
    assert res_path.json()["ticket_download_url"].endswith(
        f"/api/v1/appointments/{code_card}/confirmation.pdf"
    )

    # 6. 404 cases: unknown appointment_code, unknown patient_code, mismatched patient_code + code
    assert (
        api_client.get("/api/v1/appointments", params={"appointment_code": "APT-99999"}).status_code
        == 404
    )
    assert (
        api_client.get("/api/v1/appointments", params={"patient_code": "PAT-9999"}).status_code
        == 404
    )
    assert (
        api_client.get(
            "/api/v1/appointments",
            params={"appointment_code": code_card, "patient_code": "PAT-9999"},
        ).status_code
        == 404
    )


def test_cannot_view_or_book_past_slots_or_earlier_today_timings(
    api_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Users must not see or book yesterday's slots or today's earlier/current timing slots."""
    import importlib

    app_module = importlib.import_module("hospital_data.api.app")

    today = date.today()
    yesterday = today - timedelta(days=1)
    frozen_now = datetime.combine(today, time(11, 15))
    monkeypatch.setattr(app_module, "_current_hospital_now", lambda: frozen_now)

    SessionLocal = api_client.app.state.session_factory
    with SessionLocal() as db:
        dept = db.query(Department).filter(Department.name == "Neurology").one()
        doc = db.query(Doctor).filter(Doctor.department_id == dept.id).first()
        sched = db.query(DoctorSchedule).filter(DoctorSchedule.doctor_id == doc.id).first()

        new_slots = [
            AppointmentSlot(
                slot_code="SLT-PAST-DAY",
                schedule_id=sched.id,
                doctor_id=doc.id,
                department_id=dept.id,
                slot_date=yesterday,
                start_time=time(16, 0),
                end_time=time(16, 30),
                session_type="evening",
                slot_duration_minutes=30,
                status="available",
                data_source="TEST_DEMO",
            ),
            AppointmentSlot(
                slot_code="SLT-TODAY-0900",
                schedule_id=sched.id,
                doctor_id=doc.id,
                department_id=dept.id,
                slot_date=today,
                start_time=time(9, 0),
                end_time=time(9, 30),
                session_type="morning",
                slot_duration_minutes=30,
                status="available",
                data_source="TEST_DEMO",
            ),
            AppointmentSlot(
                slot_code="SLT-TODAY-1100",
                schedule_id=sched.id,
                doctor_id=doc.id,
                department_id=dept.id,
                slot_date=today,
                start_time=time(11, 0),
                end_time=time(11, 30),
                session_type="morning",
                slot_duration_minutes=30,
                status="available",
                data_source="TEST_DEMO",
            ),
            AppointmentSlot(
                slot_code="SLT-TODAY-1115",
                schedule_id=sched.id,
                doctor_id=doc.id,
                department_id=dept.id,
                slot_date=today,
                start_time=time(11, 15),
                end_time=time(11, 45),
                session_type="morning",
                slot_duration_minutes=30,
                status="available",
                data_source="TEST_DEMO",
            ),
            AppointmentSlot(
                slot_code="SLT-TODAY-1400",
                schedule_id=sched.id,
                doctor_id=doc.id,
                department_id=dept.id,
                slot_date=today,
                start_time=time(14, 0),
                end_time=time(14, 30),
                session_type="afternoon",
                slot_duration_minutes=30,
                status="available",
                data_source="TEST_DEMO",
            ),
            AppointmentSlot(
                slot_code="SLT-TODAY-1500",
                schedule_id=sched.id,
                doctor_id=doc.id,
                department_id=dept.id,
                slot_date=today,
                start_time=time(15, 0),
                end_time=time(15, 30),
                session_type="afternoon",
                slot_duration_minutes=30,
                status="available",
                data_source="TEST_DEMO",
            ),
        ]
        db.add_all(new_slots)
        db.commit()
        slot_ids = {s.slot_code: s.id for s in new_slots}
        dept_id = dept.id
        doc_id = doc.id

    # 1. Viewing today's slots on department & doctor endpoints excludes 09:00, 11:00, and 11:15
    dept_today = api_client.get(
        f"/api/v1/departments/{dept_id}/slots", params={"slot_date": today.isoformat()}
    )
    assert dept_today.status_code == 200
    assert [s["start_time"][:5] for s in dept_today.json()["slots"]] == ["14:00", "15:00"]

    doc_today = api_client.get(
        f"/api/v1/doctors/{doc_id}/slots",
        params={"slot_date": today.isoformat(), "status_filter": "all"},
    )
    assert doc_today.status_code == 200
    assert [s["start_time"][:5] for s in doc_today.json()["slots"]] == ["14:00", "15:00"]

    # 2. Requesting yesterday or date_from=yesterday never exposes past slots
    dept_yest = api_client.get(
        f"/api/v1/departments/{dept_id}/slots",
        params={"slot_date": yesterday.isoformat(), "status_filter": "all"},
    )
    assert dept_yest.status_code == 200
    assert dept_yest.json()["slots"] == []

    doc_range = api_client.get(
        f"/api/v1/doctors/{doc_id}/slots",
        params={"date_from": yesterday.isoformat(), "status_filter": "all"},
    )
    assert doc_range.status_code == 200
    returned_codes = {s["slot_code"] for s in doc_range.json()["slots"]}
    for past_code in ("SLT-PAST-DAY", "SLT-TODAY-0900", "SLT-TODAY-1100", "SLT-TODAY-1115"):
        assert past_code not in returned_codes

    # 3. Triage on today recommends 14:00 as earliest slot, never 09:00/11:00
    triage_res = api_client.post(
        "/api/v1/triage/recommend",
        json={"symptoms": "migraine headache", "preferred_date": today.isoformat()},
    )
    assert triage_res.status_code == 200
    neuro_docs = triage_res.json()["recommended_doctors"]
    assert neuro_docs
    assert neuro_docs[0]["next_available_slot"]["start_time"][:5] == "14:00"

    # 4. Preview & booking reject yesterday's slot and today's 11:00 / 11:15 slots with 400
    for bad_code in ("SLT-PAST-DAY", "SLT-TODAY-0900", "SLT-TODAY-1100", "SLT-TODAY-1115"):
        prev_bad = api_client.post(
            "/api/v1/appointments/preview",
            json={
                "patient_id": 1,
                "slot_id": slot_ids[bad_code],
                "reason_for_visit": "Headache",
                "booking_channel": "website",
            },
        )
        assert prev_bad.status_code == 400
        book_bad = api_client.post(
            "/api/v1/appointments",
            json={
                "patient_id": 1,
                "slot_id": slot_ids[bad_code],
                "reason_for_visit": "Headache",
                "booking_channel": "website",
                "confirmed": True,
            },
        )
        assert book_bad.status_code == 400

    # 5. Auto-select for today skips past timings and assigns 14:00; explicit 15:00 succeeds; reschedule to 11:00 fails
    auto_today = api_client.post(
        "/api/v1/appointments",
        json={
            "patient_id": 1,
            "department_id": dept_id,
            "doctor_id": doc_id,
            "appointment_date": today.isoformat(),
            "reason_for_visit": "Migraine review",
            "booking_channel": "website",
            "confirmed": True,
        },
    )
    assert auto_today.status_code == 201, auto_today.text
    assert auto_today.json()["appointment_time"][:5] == "14:00"

    explicit_1500 = api_client.post(
        "/api/v1/appointments",
        json={
            "patient_id": 1,
            "slot_id": slot_ids["SLT-TODAY-1500"],
            "reason_for_visit": "Follow-up migraine",
            "booking_channel": "website",
            "confirmed": True,
        },
    )
    assert explicit_1500.status_code == 201, explicit_1500.text
    appt_code_1500 = explicit_1500.json()["appointment_code"]

    resched_past = api_client.patch(
        f"/api/v1/appointments/{appt_code_1500}",
        json={"slot_id": slot_ids["SLT-TODAY-1100"]},
    )
    assert resched_past.status_code == 400
