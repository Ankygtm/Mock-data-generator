"""Tests for stakeholder, doctor, and customer user accounts, auth endpoints, and OPD visits list."""

from __future__ import annotations

import importlib
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from hospital_data.api.app import create_app
from hospital_data.api.auth import hash_password
from hospital_data.config import GeneratorConfig
from hospital_data.generate_mock_data import run_generation
from hospital_data.models import (
    AppointmentSlot,
    Base,
    Department,
    Doctor,
    DoctorSchedule,
    OpdVisit,
    Patient,
    UserAccount,
)


def test_seeded_users_auth_and_opd_visits_list(tmp_path: Path) -> None:
    db_file = tmp_path / "auth_demo.db"
    cfg = GeneratorConfig(
        connection="sqlite",
        database=str(db_file),
        random_seed=99,
        num_departments=5,
        num_doctors=8,
        num_patients=25,
        num_appointments=60,
        historical_days=14,
        future_days=7,
        use_scraped_data=False,
    )
    summary = run_generation(cfg, refresh=True)
    assert summary["validation_report"].passed is True

    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    app = create_app(engine=engine, confirmations_dir=tmp_path / "confirmations")

    with TestClient(app) as client:
        # 1. Seeded logins for all 3 user_types (username or email)
        for identifier, expected_role in (
            ("stakeholder", "stakeholder"),
            ("stakeholder@nepalmediciti.demo.np", "stakeholder"),
            ("doctor", "doctor"),
            ("patient", "customer"),
        ):
            res = client.post(
                "/api/v1/auth/login",
                json={
                    "identifier": identifier,
                    "password": "password123",
                    "expected_user_type": expected_role,
                },
            )
            assert res.status_code == 200, res.text
            body = res.json()
            assert body["token_type"] == "bearer"
            assert body["user"]["user_type"] == expected_role
            assert body["user"]["username"]
            assert body["user"]["email"]
            assert "password_hash" not in body["user"]

            me_res = client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {body['access_token']}"},
            )
            assert me_res.status_code == 200
            assert me_res.json()["username"] == body["user"]["username"]

        # 2. Role mismatch & bad password handling
        mismatch_res = client.post(
            "/api/v1/auth/login",
            json={
                "identifier": "doctor",
                "password": "password123",
                "expected_user_type": "stakeholder",
            },
        )
        assert mismatch_res.status_code == 403

        bad_pw_res = client.post(
            "/api/v1/auth/login",
            json={"identifier": "stakeholder", "password": "wrong-password"},
        )
        assert bad_pw_res.status_code == 401

        unauth_me = client.get("/api/v1/auth/me")
        assert unauth_me.status_code == 401

        # 3. Register new customer account -> creates linked patient row
        reg_res = client.post(
            "/api/v1/auth/register",
            json={
                "name": "Sita Maharjan",
                "username": "sita.m",
                "email": "sita.m@example.np",
                "password": "secret123",
                "user_type": "customer",
                "phone_number": "9841001122",
                "date_of_birth": "1992-06-15",
                "gender": "female",
                "address": "Patan, Lalitpur",
            },
        )
        assert reg_res.status_code == 201, reg_res.text
        reg_body = reg_res.json()
        assert reg_body["user"]["user_type"] == "customer"
        assert reg_body["user"]["patient_id"] is not None
        assert reg_body["user"]["patient_code"].startswith("PAT-")

        dup_res = client.post(
            "/api/v1/auth/register",
            json={
                "name": "Duplicate User",
                "username": "sita.m",
                "email": "other@example.np",
                "password": "secret123",
            },
        )
        assert dup_res.status_code == 409

        # 4. List users filtered by role
        users_res = client.get("/api/v1/users", params={"user_type": "doctor"})
        assert users_res.status_code == 200
        assert users_res.json()["total"] >= 1
        assert all(u["user_type"] == "doctor" for u in users_res.json()["items"])

        # 5. List OPD visits filtered by doctor_id & visit_status
        doc_login = client.post(
            "/api/v1/auth/login",
            json={"identifier": "doctor", "password": "password123"},
        ).json()
        doc_id = doc_login["user"]["doctor_id"]
        assert doc_id is not None

        visits_res = client.get(
            "/api/v1/opd-visits",
            params={"doctor_id": doc_id, "visit_status": "completed", "limit": 10},
        )
        assert visits_res.status_code == 200, visits_res.text
        v_body = visits_res.json()
        assert v_body["total"] >= 1
        assert all(v["doctor_id"] == doc_id and v["visit_status"] == "completed" for v in v_body["items"])


def test_doctor_by_username_today_profile_slots_and_patients_to_attend(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app_module = importlib.import_module("hospital_data.api.app")
    today = date.today()
    marker = "DOC_TODAY_TEST"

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

    with SessionLocal() as db:
        dept = Department(
            department_code="DEP-001",
            name="Internal Medicine",
            description="Outpatient medical care",
            is_active=True,
            data_source=marker,
        )
        db.add(dept)
        db.flush()

        doc = Doctor(
            doctor_code="DOC-0001",
            full_name="Dr. Asha Adhikari",
            department_id=dept.id,
            designation="Senior Consultant",
            specialization="Internal Medicine",
            qualification="MD Internal Medicine",
            years_of_experience=14,
            consultation_fee_npr=Decimal("1200.00"),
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
            opd_end_time=time(16, 0),
            slot_duration_minutes=30,
            is_working_day=True,
            is_reduced_hours=False,
            effective_from=today - timedelta(days=7),
            effective_to=today + timedelta(days=7),
            data_source=marker,
        )
        db.add(sched)
        db.flush()

        slots = [
            AppointmentSlot(
                slot_code="SLT-0900",
                schedule_id=sched.id,
                doctor_id=doc.id,
                department_id=dept.id,
                slot_date=today,
                start_time=time(9, 0),
                end_time=time(9, 30),
                session_type="morning",
                slot_duration_minutes=30,
                status="available",
                data_source=marker,
            ),
            AppointmentSlot(
                slot_code="SLT-1000",
                schedule_id=sched.id,
                doctor_id=doc.id,
                department_id=dept.id,
                slot_date=today,
                start_time=time(10, 0),
                end_time=time(10, 30),
                session_type="morning",
                slot_duration_minutes=30,
                status="available",
                data_source=marker,
            ),
            AppointmentSlot(
                slot_code="SLT-1300",
                schedule_id=sched.id,
                doctor_id=doc.id,
                department_id=dept.id,
                slot_date=today,
                start_time=time(13, 0),
                end_time=time(13, 30),
                session_type="afternoon",
                slot_duration_minutes=30,
                status="available",
                data_source=marker,
            ),
            AppointmentSlot(
                slot_code="SLT-1400",
                schedule_id=sched.id,
                doctor_id=doc.id,
                department_id=dept.id,
                slot_date=today,
                start_time=time(14, 0),
                end_time=time(14, 30),
                session_type="afternoon",
                slot_duration_minutes=30,
                status="available",
                data_source=marker,
            ),
            AppointmentSlot(
                slot_code="SLT-1500",
                schedule_id=sched.id,
                doctor_id=doc.id,
                department_id=dept.id,
                slot_date=today,
                start_time=time(15, 0),
                end_time=time(15, 30),
                session_type="afternoon",
                slot_duration_minutes=30,
                status="available",
                data_source=marker,
            ),
            AppointmentSlot(
                slot_code="SLT-1600",
                schedule_id=sched.id,
                doctor_id=doc.id,
                department_id=dept.id,
                slot_date=today,
                start_time=time(16, 0),
                end_time=time(16, 30),
                session_type="evening",
                slot_duration_minutes=30,
                status="available",
                data_source=marker,
            ),
        ]
        db.add_all(slots)
        db.flush()

        patients = [
            Patient(
                patient_code=f"PAT-000{i}",
                full_name=f"Patient {i}",
                date_of_birth=date(1990, 1, i),
                gender="female" if i % 2 == 0 else "male",
                phone_number=f"+977-98000-0000{i}",
                address="Jawalakhel, Lalitpur",
                municipality="Lalitpur Metropolitan",
                location_area="Jawalakhel",
                blood_group="O+",
                registration_date=today,
                registration_type="new",
                data_source=marker,
            )
            for i in range(1, 5)
        ]
        db.add_all(patients)
        db.flush()

        db.add_all(
            [
                UserAccount(
                    user_code="USR-0001",
                    name=doc.full_name,
                    username="dr.asha",
                    email="dr.asha@nepalmediciti.demo.np",
                    password_hash=hash_password("password123", salt="doc", iterations=1000),
                    user_type="doctor",
                    doctor_id=doc.id,
                    is_active=True,
                    data_source=marker,
                ),
                UserAccount(
                    user_code="USR-0002",
                    name="Stakeholder User",
                    username="stakeholder",
                    email="stakeholder@nepalmediciti.demo.np",
                    password_hash=hash_password("password123", salt="stk", iterations=1000),
                    user_type="stakeholder",
                    is_active=True,
                    data_source=marker,
                ),
            ]
        )
        db.commit()
        slot_by_code = {s.slot_code: s.id for s in slots}
        pat_ids = [p.id for p in patients]

    app = create_app(engine=engine, confirmations_dir=tmp_path / "confirmations")
    with TestClient(app) as client:
        # Freeze to 08:00 while booking today's morning/afternoon appointments
        monkeypatch.setattr(
            app_module, "_current_hospital_now", lambda: datetime.combine(today, time(8, 0))
        )

        # Book 10:00 (will complete), 13:00 (will check_in), 14:00 (stays pending), 16:00 (will cancel)
        booked = {}
        for idx, code in enumerate(("SLT-1000", "SLT-1300", "SLT-1400", "SLT-1600")):
            r = client.post(
                "/api/v1/appointments",
                json={
                    "patient_id": pat_ids[idx],
                    "slot_id": slot_by_code[code],
                    "reason_for_visit": f"Consultation {code}",
                    "booking_channel": "website",
                    "confirmed": True,
                },
            )
            assert r.status_code == 201, r.text
            booked[code] = r.json()

        # Complete 10:00 visit and cancel 16:00 appointment
        comp = client.post(
            f"/api/v1/appointments/{booked['SLT-1000']['appointment_code']}/confirm-visit",
            json={"clinical_notes": "Completed morning check."},
        )
        assert comp.status_code == 200
        canc = client.post(
            f"/api/v1/appointments/{booked['SLT-1600']['appointment_code']}/cancel",
            json={"reason": "Patient rescheduled"},
        )
        assert canc.status_code == 200

        # Mark 13:00 visit as checked_in
        with SessionLocal() as db:
            v_1300 = (
                db.query(OpdVisit)
                .filter(OpdVisit.visit_code == booked["SLT-1300"]["visit_code"])
                .one()
            )
            v_1300.visit_status = "checked_in"
            db.commit()

        # Advance time to 11:15 (09:00 and 10:00 are now in the past)
        monkeypatch.setattr(
            app_module, "_current_hospital_now", lambda: datetime.combine(today, time(11, 15))
        )

        res = client.get("/api/v1/doctors/by-username/dr.asha/today")
        assert res.status_code == 200, res.text
        data = res.json()

        assert data["date"] == today.isoformat()
        assert data["user"]["username"] == "dr.asha"
        assert data["profile"]["full_name"] == "Dr. Asha Adhikari"
        assert data["profile"]["department_name"] == "Internal Medicine"

        assert data["total_scheduled_patients_today"] == 3
        assert data["completed_patients_today"] == 1
        assert data["checked_in_patients_today"] == 1
        assert data["pending_patients_today"] == 1
        assert data["total_patients_to_attend"] == 2
        assert [p["appointment_time"][:5] for p in data["patients_to_attend"]] == ["13:00", "14:00"]

        # Default excludes past 09:00 and 10:00 slots
        assert [s["start_time"][:5] for s in data["today_slots"]] == [
            "13:00",
            "14:00",
            "15:00",
            "16:00",
        ]
        assert data["today_slots_summary"] == {
            "total_slots": 4,
            "available_slots": 2,
            "booked_slots": 2,
            "unavailable_slots": 0,
        }

        # include_past_slots=true returns all 6 slots on today
        res_all = client.get(
            "/api/v1/doctors/by-username/dr.asha/today",
            params={"include_past_slots": True},
        )
        assert res_all.status_code == 200
        assert len(res_all.json()["today_slots"]) == 6

        # Error checks: non-doctor user -> 400, unknown username -> 404
        non_doc = client.get("/api/v1/doctors/by-username/stakeholder/today")
        assert non_doc.status_code == 400
        missing = client.get("/api/v1/doctors/by-username/unknown.user/today")
        assert missing.status_code == 404
