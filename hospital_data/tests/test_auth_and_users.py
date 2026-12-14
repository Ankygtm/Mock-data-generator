"""Tests for stakeholder, doctor, and customer user accounts, auth endpoints, and OPD visits list."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from hospital_data.api.app import create_app
from hospital_data.config import GeneratorConfig
from hospital_data.generate_mock_data import run_generation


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
