"""Tests for the streamlined 13-table clinical storyline, linked revenue, and stakeholder analytics."""

from __future__ import annotations

import importlib
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, inspect, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from hospital_data.api.app import create_app
from hospital_data.config import GeneratorConfig
from hospital_data.generate_mock_data import run_generation
from hospital_data.models import (
    AppointmentSlot,
    Base,
    Department,
    Doctor,
    DoctorSchedule,
    HealthPackage,
    LabOrder,
    MODEL_ORDER,
    OpdVisit,
    Prescription,
)


def test_mock_generation_13_tables_prescriptions_and_linked_revenue(tmp_path: Path) -> None:
    db_file = tmp_path / "intel_mock.db"
    cfg = GeneratorConfig(
        connection="sqlite",
        database=str(db_file),
        random_seed=77,
        num_departments=6,
        num_doctors=12,
        num_patients=60,
        num_appointments=180,
        historical_days=20,
        future_days=10,
        use_scraped_data=False,
    )
    summary = run_generation(cfg, refresh=True)
    report = summary["validation_report"]

    assert report.passed is True
    assert len(MODEL_ORDER) == 14
    assert report.table_counts["opd_visits"] > 0
    assert report.table_counts["prescriptions"] > 0
    assert report.table_counts["lab_orders"] > 0
    assert report.table_counts["health_packages"] > 0
    assert report.table_counts["users"] > 0

    engine = create_engine(f"sqlite:///{db_file}", future=True)
    table_names = set(inspect(engine).get_table_names())
    assert "emergency_visits" not in table_names
    assert "visit_vitals" not in table_names
    assert not any(t.startswith("shc_") for t in table_names)
    for expected in (
        "health_packages",
        "lab_orders",
        "opd_visits",
        "prescriptions",
        "diagnoses",
        "appointments",
        "patients",
        "users",
    ):
        assert expected in table_names

    SessionLocal = sessionmaker(bind=engine, future=True)
    with SessionLocal() as session:
        completed_visits = list(
            session.execute(
                select(OpdVisit).where(OpdVisit.visit_status == "completed")
            )
            .scalars()
            .all()
        )
        assert len(completed_visits) > 0
        for v in completed_visits:
            assert v.chief_complaint
            assert v.clinical_notes
            assert v.examination_findings
            assert v.vitals_summary
            assert v.advice_and_precautions
            labs = list(
                session.execute(select(LabOrder).where(LabOrder.visit_id == v.id))
                .scalars()
                .all()
            )
            expected_tests_fee = sum(
                (Decimal(str(l.test_fee_npr or 0)) for l in labs), Decimal("0.00")
            )
            assert Decimal(str(v.recommended_tests_fee_npr)) == expected_tests_fee
            assert Decimal(str(v.total_visit_revenue_npr)) == (
                Decimal(str(v.consultation_fee_npr)) + expected_tests_fee
            )

        sample_rx = list(session.execute(select(Prescription).limit(20)).scalars().all())
        assert len(sample_rx) > 0
        assert all(rx.route and rx.timing for rx in sample_rx)


def test_full_continuous_clinical_storyline_and_stakeholder_analytics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app_module = importlib.import_module("hospital_data.api.app")
    today = date.today()
    monkeypatch.setattr(
        app_module,
        "_current_hospital_now",
        lambda: datetime.combine(today, time(8, 0)),
    )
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
    SessionLocal = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    today = date.today()
    marker = "STORYLINE_TEST"

    with SessionLocal() as db:
        dept = Department(
            department_code="DEP-001",
            name="Internal Medicine",
            description="General outpatient adult care.",
            is_active=True,
            data_source=marker,
        )
        db.add(dept)
        db.flush()

        doc = Doctor(
            doctor_code="DOC-0001",
            full_name="Dr. Asha Adhikari",
            department_id=dept.id,
            designation="Consultant Physician",
            specialization="Internal Medicine",
            qualification="MD Internal Medicine",
            years_of_experience=12,
            consultation_fee_npr=Decimal("1000.00"),
            currency="NPR",
            is_active=True,
            data_source=marker,
        )
        db.add(doc)
        db.flush()

        sched = DoctorSchedule(
            schedule_code="SCH-0001",
            doctor_id=doc.id,
            department_id=dept.id,
            day_of_week=today.weekday(),
            day_name=today.strftime("%A"),
            session_type="morning",
            opd_start_time=time(9, 0),
            opd_end_time=time(13, 0),
            slot_duration_minutes=30,
            is_working_day=True,
            is_reduced_hours=False,
            effective_from=today - timedelta(days=30),
            effective_to=today + timedelta(days=30),
            data_source=marker,
        )
        db.add(sched)
        db.flush()

        slots = [
            AppointmentSlot(
                slot_code=f"SLT-000{i}",
                schedule_id=sched.id,
                doctor_id=doc.id,
                department_id=dept.id,
                slot_date=today,
                start_time=time(10 + i, 0),
                end_time=time(10 + i, 30),
                session_type="morning",
                slot_duration_minutes=30,
                status="available",
                data_source=marker,
            )
            for i in range(1, 4)
        ]
        db.add_all(slots)

        pkg = HealthPackage(
            package_code="PKG-001",
            name="Executive Wellness Checkup",
            description="Comprehensive preventive health screening package.",
            included_tests="CBC, Lipid Profile, HbA1c, LFT, RFT",
            price_npr=Decimal("6500.00"),
            original_price_npr=Decimal("8000.00"),
            savings_npr=Decimal("1500.00"),
            currency="NPR",
            is_active=True,
            source_url="https://example.demo.np/packages/executive",
            data_source=marker,
        )
        db.add(pkg)
        db.commit()
        slot_ids = [s.id for s in slots]
        dept_id = dept.id
        doc_id = doc.id

    app = create_app(engine=engine, confirmations_dir=tmp_path / "confirmations")
    with TestClient(app) as client:
        _run_storyline_assertions(client, dept_id, doc_id, slot_ids, today)


def _run_storyline_assertions(
    client: TestClient,
    dept_id: int,
    doc_id: int,
    slot_ids: list[int],
    today: date,
) -> None:
    # 1. Register new patient without optional clinical history fields
    reg_res = client.post(
        "/api/v1/patients",
        json={
            "full_name": "Bikram Gurung",
            "date_of_birth": "1986-04-12",
            "gender": "male",
            "phone_number": "9841223344",
            "email": "bikram@example.np",
            "address": "Jawalakhel, Lalitpur",
        },
    )
    assert reg_res.status_code == 201, reg_res.text
    pat_data = reg_res.json()["patient"]
    pat_id = pat_data["id"]
    pat_code = pat_data["patient_code"]
    assert pat_data["registration_type"] == "new"
    assert pat_data["municipality"] == "Lalitpur Metropolitan"
    assert pat_data["location_area"] == "Jawalakhel"

    # 2. Visit 1 — Book first appointment -> pending OPD visit created
    book1_res = client.post(
        "/api/v1/appointments",
        json={
            "patient_id": pat_id,
            "slot_id": slot_ids[0],
            "doctor_id": doc_id,
            "department_id": dept_id,
            "reason_for_visit": "Persistent headache and dizziness for 3 days",
            "booking_channel": "ai_booking_agent",
            "confirmed": True,
        },
    )
    assert book1_res.status_code == 201, book1_res.text
    b1 = book1_res.json()
    appt1_code = b1["appointment_code"]
    visit1_code = b1["visit_code"]
    assert b1["visit_status"] == "pending"
    assert b1["patient"]["registration_type"] == "new"
    assert "opd_visits" in b1["tables_updated"]
    v1_pending = client.get(f"/api/v1/opd-visits/{visit1_code}")
    assert v1_pending.status_code == 200
    assert v1_pending.json()["visit_type"] == "new_consultation"
    assert v1_pending.json()["revenue"] == {
        "consultation_fee_npr": 1000.0,
        "recommended_tests_fee_npr": 0.0,
        "total_visit_revenue_npr": 1000.0,
        "currency": "NPR",
    }

    # 3. Doctor pre-visit clinical summary review
    pre_sum = client.get(f"/api/v1/patients/{pat_code}/clinical-summary")
    assert pre_sum.status_code == 200, pre_sum.text
    pre_data = pre_sum.json()
    assert pre_data["total_visits"] == 1
    assert pre_data["completed_visits"] == 0
    assert pre_data["pending_visits"] == 1
    assert pre_data["last_visit"] is None

    # 4. Doctor confirms Visit 1 digitally with notes, vitals, diagnoses, prescription & tests
    confirm1_res = client.post(
        f"/api/v1/appointments/{appt1_code}/confirm-visit",
        json={
            "chief_complaint": "Persistent occipital headache and elevated BP",
            "clinical_notes": "Home BP readings 150/95 mmHg over past 3 days.",
            "examination_findings": "Alert, normal heart sounds S1/S2, no pedal edema.",
            "vitals_summary": "BP 152/94 mmHg, HR 82 bpm, Temp 98.4 F, SpO2 98%",
            "advice_and_precautions": "Low-salt DASH diet, 30 min daily walk, monitor BP.",
            "follow_up_date": (today + timedelta(days=14)).isoformat(),
            "known_allergies": "Penicillin",
            "diagnoses": [
                {
                    "diagnosis_name": "Hypertension",
                    "icd10_code": "I10",
                    "diagnosis_type": "primary",
                    "severity": "moderate",
                    "notes": "Newly detected stage 2 hypertension.",
                }
            ],
            "prescriptions": [
                {
                    "medication_name": "Amlodipine",
                    "dosage": "5 mg",
                    "frequency": "Once daily",
                    "route": "Oral",
                    "timing": "After breakfast",
                    "duration_days": 30,
                    "instructions": "Take every morning with water.",
                }
            ],
            "recommended_tests": [
                {
                    "test_name": "Lipid Profile",
                    "test_category": "Biochemistry",
                    "priority": "routine",
                    "test_fee_npr": 1200.0,
                },
                {
                    "test_name": "ECG",
                    "test_category": "Cardiology Diagnostics",
                    "priority": "routine",
                    "test_fee_npr": 600.0,
                },
            ],
            "consultation_duration_minutes": 25,
        },
    )
    assert confirm1_res.status_code == 200, confirm1_res.text
    c1 = confirm1_res.json()
    assert c1["visit_status"] == "completed"
    assert c1["revenue"] == {
        "consultation_fee_npr": 1000.0,
        "recommended_tests_fee_npr": 1800.0,
        "total_visit_revenue_npr": 2800.0,
        "currency": "NPR",
    }
    assert set(c1["tables_updated"]) >= {
        "appointments",
        "opd_visits",
        "diagnoses",
        "prescriptions",
        "lab_orders",
        "patient_medical_histories",
    }

    # Duplicate confirmation should return 409 Conflict
    dup_res = client.post(
        f"/api/v1/appointments/{appt1_code}/confirm-visit",
        json={"clinical_notes": "Duplicate attempt"},
    )
    assert dup_res.status_code == 409

    # 5. Patient views prescriptions, visit detail & looks up recommended test receipt
    rx_view1 = client.get(f"/api/v1/patients/{pat_code}/prescriptions")
    assert rx_view1.status_code == 200, rx_view1.text
    rx1_body = rx_view1.json()
    assert rx1_body["total_visits"] == 1
    assert rx1_body["total_prescriptions"] == 1
    rx_item = rx1_body["visits"][0]["prescriptions"][0]
    assert rx_item["medication_name"] == "Amlodipine"
    assert rx_item["route"] == "Oral"
    assert rx_item["timing"] == "After breakfast"
    assert len(rx1_body["visits"][0]["recommended_tests"]) == 2

    visit_det = client.get(f"/api/v1/opd-visits/{visit1_code}")
    assert visit_det.status_code == 200
    assert visit_det.json()["revenue"]["total_visit_revenue_npr"] == 2800.0

    first_test = c1["recommended_tests"][0]
    lab_lookup = client.post(
        "/api/v1/lab-reports/lookup",
        json={
            "sample_id": first_test["sample_id"],
            "password": first_test["report_access_password"],
        },
    )
    assert lab_lookup.status_code == 200, lab_lookup.text
    assert lab_lookup.json()["test_name"] == "Lipid Profile"

    # 6. Visit 2 — Patient books again -> auto-promoted to returning + follow_up
    book2_res = client.post(
        "/api/v1/appointments",
        json={
            "patient_id": pat_id,
            "slot_id": slot_ids[1],
            "doctor_id": doc_id,
            "department_id": dept_id,
            "reason_for_visit": "BP follow-up review with lipid and ECG results",
            "booking_channel": "ai_booking_agent",
            "confirmed": True,
        },
    )
    assert book2_res.status_code == 201, book2_res.text
    b2 = book2_res.json()
    appt2_code = b2["appointment_code"]
    visit2_code = b2["visit_code"]
    assert b2["patient"]["registration_type"] == "returning"
    v2_pending = client.get(f"/api/v1/opd-visits/{visit2_code}")
    assert v2_pending.status_code == 200
    assert v2_pending.json()["visit_type"] == "follow_up"

    # 7. Doctor views longitudinal clinical summary before Visit 2
    sum2_res = client.get(f"/api/v1/patients/{pat_code}/clinical-summary")
    assert sum2_res.status_code == 200, sum2_res.text
    sum2 = sum2_res.json()
    assert sum2["completed_visits"] == 1
    assert sum2["pending_visits"] == 1
    assert sum2["last_visit"] is not None
    assert sum2["last_visit"]["visit_code"] == visit1_code
    assert "Penicillin" in sum2["known_allergies"]
    assert "Hypertension" in sum2["active_conditions"]
    assert any("Amlodipine" in m for m in sum2["current_medications"])
    assert visit1_code in sum2["summary_text"]

    # 8. Doctor confirms Visit 2 with follow-up prescription & test
    confirm2_res = client.post(
        f"/api/v1/appointments/{appt2_code}/confirm-visit",
        json={
            "chief_complaint": "Follow-up BP evaluation",
            "clinical_notes": "BP improved to 134/86 mmHg. Adding low-dose ARB.",
            "vitals_summary": "BP 134/86 mmHg, HR 76 bpm",
            "diagnoses": [
                {
                    "diagnosis_name": "Hypertension",
                    "icd10_code": "I10",
                    "diagnosis_type": "primary",
                    "severity": "mild",
                }
            ],
            "prescriptions": [
                {
                    "medication_name": "Losartan",
                    "dosage": "50 mg",
                    "frequency": "Once daily",
                    "route": "Oral",
                    "timing": "Before breakfast",
                    "duration_days": 30,
                }
            ],
            "recommended_tests": [
                {
                    "test_name": "Renal Function Test",
                    "test_category": "Biochemistry",
                    "priority": "routine",
                    "test_fee_npr": 900.0,
                }
            ],
        },
    )
    assert confirm2_res.status_code == 200, confirm2_res.text
    c2 = confirm2_res.json()
    assert c2["revenue"]["total_visit_revenue_npr"] == 1900.0

    # 9. Patient views both confirmed visits & prescriptions
    rx_view2 = client.get(f"/api/v1/patients/{pat_code}/prescriptions")
    assert rx_view2.status_code == 200
    assert rx_view2.json()["total_visits"] == 2
    assert rx_view2.json()["total_prescriptions"] == 2

    # 10. Stakeholder Analytics (default this_month and custom date range)
    for query_params in (
        {},
        {"start_date": today.isoformat(), "end_date": today.isoformat()},
    ):
        intel_res = client.get("/api/v1/analytics/patient-intelligence", params=query_params)
        assert intel_res.status_code == 200, intel_res.text
        intel = intel_res.json()
        assert "emergency_visits" not in intel
        assert intel["opd_visits"]["total_opd_visits"] == 2
        assert intel["opd_visits"]["completed_opd_visits"] == 2
        assert intel["revenue"]["completed_consultation_revenue_npr"] == 2000.0
        assert intel["revenue"]["recommended_tests_revenue_npr"] == 2700.0
        assert intel["revenue"]["total_realized_revenue_npr"] == 4700.0
        assert intel["returning_patients"]["total_returning_patients"] == 1
        assert intel["returning_patients"]["repeat_visits_within_range"] == 1
        assert intel["most_common_disease"]["disease_name"] == "Hypertension"
        assert intel["prescription_summary"]["total_prescriptions_issued"] == 2
        assert intel["recommended_tests_summary"]["total_tests_recommended"] == 3
        assert intel["recommended_tests_summary"]["total_tests_revenue_npr"] == 2700.0
        muni_entry = intel["location_wise_patients"]["by_municipality"][0]
        assert muni_entry["municipality"] == "Lalitpur Metropolitan"
        assert "total_emergency_visits" not in muni_entry

    # 11. Real-time Health Packages remain available
    pkg_res = client.get("/api/v1/health-packages")
    assert pkg_res.status_code == 200, pkg_res.text
    pkgs = pkg_res.json()
    assert pkgs["total"] == 1
    assert pkgs["items"][0]["name"] == "Executive Wellness Checkup"
