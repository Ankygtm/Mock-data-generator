"""Post-insert data integrity validator and AI agent query smoke tests."""

from __future__ import annotations

import argparse
import logging
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from hospital_data.config import GeneratorConfig
from hospital_data.database import get_hospital_engine, session_scope, test_connection
from hospital_data.models import (
    Appointment,
    AppointmentSlot,
    Department,
    Diagnosis,
    Doctor,
    DoctorSchedule,
    HealthPackage,
    LabOrder,
    MODEL_ORDER,
    OpdVisit,
    Patient,
    PatientMedicalHistory,
    Prescription,
    SymptomDepartmentMapping,
    VisitVital,
)

logger = logging.getLogger(__name__)


@dataclass
class ValidationCheckResult:
    """Result of a single validation rule."""

    name: str
    passed: bool
    details: str


@dataclass
class ValidationReport:
    """Aggregated validation report and AI agent smoke query output."""

    passed: bool
    checks: list[ValidationCheckResult] = field(default_factory=list)
    table_counts: dict[str, int] = field(default_factory=dict)
    agent_query_samples: dict[str, Any] = field(default_factory=dict)


def _fetch_demo_rows(session: Session, model: Any, marker: str) -> list[Any]:
    return list(
        session.execute(select(model).where(model.data_source == marker)).scalars().all()
    )


def validate_demo_data(session: Session, config: GeneratorConfig) -> ValidationReport:
    """Run all 14 consistency, relational, and business-rule checks on generated demo data."""
    marker = config.demo_source_marker
    prefix = config.synthetic_note_prefix
    ref_date = config.reference_date

    table_counts: dict[str, int] = {}
    for model in MODEL_ORDER:
        cnt = session.execute(
            select(func.count()).select_from(model).where(model.data_source == marker)
        ).scalar_one()
        table_counts[model.__tablename__] = int(cnt or 0)

    departments = _fetch_demo_rows(session, Department, marker)
    doctors = _fetch_demo_rows(session, Doctor, marker)
    patients = _fetch_demo_rows(session, Patient, marker)
    histories = _fetch_demo_rows(session, PatientMedicalHistory, marker)
    schedules = _fetch_demo_rows(session, DoctorSchedule, marker)
    slots = _fetch_demo_rows(session, AppointmentSlot, marker)
    appointments = _fetch_demo_rows(session, Appointment, marker)
    visits = _fetch_demo_rows(session, OpdVisit, marker)
    vitals = _fetch_demo_rows(session, VisitVital, marker)
    diagnoses = _fetch_demo_rows(session, Diagnosis, marker)
    prescriptions = _fetch_demo_rows(session, Prescription, marker)
    lab_orders = _fetch_demo_rows(session, LabOrder, marker)
    mappings = _fetch_demo_rows(session, SymptomDepartmentMapping, marker)
    health_packages = _fetch_demo_rows(session, HealthPackage, marker)

    dept_by_id = {d.id: d for d in departments}
    doc_by_id = {d.id: d for d in doctors}
    pat_by_id = {p.id: p for p in patients}
    sched_by_id = {s.id: s for s in schedules}
    slot_by_id = {s.id: s for s in slots}
    appt_by_id = {a.id: a for a in appointments}
    visit_by_id = {v.id: v for v in visits}

    checks: list[ValidationCheckResult] = []

    # 1. Non-empty demo record counts across all 13 tables
    empty_tables = [tbl for tbl, cnt in table_counts.items() if cnt == 0]
    checks.append(
        ValidationCheckResult(
            name="1. Non-empty demo tables",
            passed=len(empty_tables) == 0,
            details=(
                "All 13 tables populated."
                if not empty_tables
                else f"Empty demo tables: {', '.join(empty_tables)}"
            ),
        )
    )

    # 2. Foreign key integrity across all child->parent references
    fk_errors: list[str] = []
    for doc in doctors:
        if doc.department_id not in dept_by_id:
            fk_errors.append(f"Doctor {doc.doctor_code} -> missing department {doc.department_id}")
    for mh in histories:
        if mh.patient_id not in pat_by_id:
            fk_errors.append(f"History {mh.history_code} -> missing patient {mh.patient_id}")
    for sc in schedules:
        if sc.doctor_id not in doc_by_id or sc.department_id not in dept_by_id:
            fk_errors.append(f"Schedule {sc.schedule_code} -> missing doctor/department")
    for sl in slots:
        if (
            sl.schedule_id not in sched_by_id
            or sl.doctor_id not in doc_by_id
            or sl.department_id not in dept_by_id
        ):
            fk_errors.append(f"Slot {sl.slot_code} -> missing schedule/doctor/department")
    for ap in appointments:
        if (
            ap.patient_id not in pat_by_id
            or ap.doctor_id not in doc_by_id
            or ap.department_id not in dept_by_id
            or ap.slot_id not in slot_by_id
        ):
            fk_errors.append(f"Appointment {ap.appointment_code} -> missing FK parent")
    for v in visits:
        if (
            v.appointment_id not in appt_by_id
            or v.patient_id not in pat_by_id
            or v.doctor_id not in doc_by_id
            or v.department_id not in dept_by_id
        ):
            fk_errors.append(f"Visit {v.visit_code} -> missing FK parent")
    for vt in vitals:
        if vt.visit_id not in visit_by_id or vt.patient_id not in pat_by_id:
            fk_errors.append(f"Vital {vt.vital_code} -> missing visit/patient")
    for dg in diagnoses:
        if (
            dg.visit_id not in visit_by_id
            or dg.patient_id not in pat_by_id
            or dg.doctor_id not in doc_by_id
        ):
            fk_errors.append(f"Diagnosis {dg.diagnosis_code} -> missing FK parent")
    for pr in prescriptions:
        if (
            pr.visit_id not in visit_by_id
            or pr.patient_id not in pat_by_id
            or pr.doctor_id not in doc_by_id
        ):
            fk_errors.append(f"Prescription {pr.prescription_code} -> missing FK parent")
    for lo in lab_orders:
        if (
            lo.visit_id not in visit_by_id
            or lo.patient_id not in pat_by_id
            or lo.doctor_id not in doc_by_id
        ):
            fk_errors.append(f"LabOrder {lo.lab_order_code} -> missing FK parent")
    for mp in mappings:
        if mp.department_id not in dept_by_id:
            fk_errors.append(f"Mapping {mp.mapping_code} -> missing department")

    checks.append(
        ValidationCheckResult(
            name="2. Foreign key integrity",
            passed=len(fk_errors) == 0,
            details=(
                "All child records reference valid parent records."
                if not fk_errors
                else f"{len(fk_errors)} FK errors (e.g., {fk_errors[0]})"
            ),
        )
    )

    # 3. Doctor belongs to department across schedules, slots, appointments, visits
    dept_mismatch_errors: list[str] = []
    for sc in schedules:
        doc = doc_by_id.get(sc.doctor_id)
        if doc and doc.department_id != sc.department_id:
            dept_mismatch_errors.append(f"Schedule {sc.schedule_code}")
    for sl in slots:
        doc = doc_by_id.get(sl.doctor_id)
        if doc and doc.department_id != sl.department_id:
            dept_mismatch_errors.append(f"Slot {sl.slot_code}")
    for ap in appointments:
        doc = doc_by_id.get(ap.doctor_id)
        if doc and doc.department_id != ap.department_id:
            dept_mismatch_errors.append(f"Appointment {ap.appointment_code}")
    for v in visits:
        doc = doc_by_id.get(v.doctor_id)
        if doc and doc.department_id != v.department_id:
            dept_mismatch_errors.append(f"Visit {v.visit_code}")

    checks.append(
        ValidationCheckResult(
            name="3. Doctor-department consistency",
            passed=len(dept_mismatch_errors) == 0,
            details=(
                "Every schedule, slot, appointment, and visit matches the doctor's department."
                if not dept_mismatch_errors
                else f"{len(dept_mismatch_errors)} mismatches (e.g., {dept_mismatch_errors[0]})"
            ),
        )
    )

    # 4. Zero duplicate non-cancelled appointments on same slot_id or (doctor_id, date, time)
    active_by_slot: dict[int, int] = defaultdict(int)
    active_by_doc_dt: dict[tuple[int, date, Any], int] = defaultdict(int)
    for ap in appointments:
        if ap.booking_status != "cancelled":
            active_by_slot[ap.slot_id] += 1
            active_by_doc_dt[(ap.doctor_id, ap.appointment_date, ap.appointment_time)] += 1
    dup_slots = [sid for sid, cnt in active_by_slot.items() if cnt > 1]
    dup_doc_dt = [k for k, cnt in active_by_doc_dt.items() if cnt > 1]
    checks.append(
        ValidationCheckResult(
            name="4. No duplicate doctor/slot bookings",
            passed=len(dup_slots) == 0 and len(dup_doc_dt) == 0,
            details=(
                "Zero slot conflicts across all non-cancelled appointments."
                if not dup_slots and not dup_doc_dt
                else f"Conflicts: {len(dup_slots)} duplicate slot_ids, {len(dup_doc_dt)} duplicate doctor+datetime"
            ),
        )
    )

    # 5. Every non-cancelled appointment's slot has status == 'booked'
    unbooked_active = [
        ap.appointment_code
        for ap in appointments
        if ap.booking_status != "cancelled" and slot_by_id[ap.slot_id].status != "booked"
    ]
    checks.append(
        ValidationCheckResult(
            name="5. Active appointments lock slots",
            passed=len(unbooked_active) == 0,
            details=(
                "All non-cancelled appointments have slot status='booked'."
                if not unbooked_active
                else f"{len(unbooked_active)} active appointments have unbooked slots"
            ),
        )
    )

    # 6. Every cancelled appointment's slot has status == 'available' (unless re-booked by active appt)
    unreleased_cancelled = [
        ap.appointment_code
        for ap in appointments
        if ap.booking_status == "cancelled"
        and active_by_slot.get(ap.slot_id, 0) == 0
        and slot_by_id[ap.slot_id].status != "available"
    ]
    checks.append(
        ValidationCheckResult(
            name="6. Cancelled appointments release slots",
            passed=len(unreleased_cancelled) == 0,
            details=(
                "All cancelled appointments released their slots to status='available'."
                if not unreleased_cancelled
                else f"{len(unreleased_cancelled)} cancelled appointments still block slots"
            ),
        )
    )

    # 7. Exact 1-to-1 between completed appointments and opd_visits
    completed_appts = {ap.id: ap for ap in appointments if ap.booking_status == "completed"}
    visit_appt_ids = {v.appointment_id for v in visits}
    missing_visits = set(completed_appts.keys()) - visit_appt_ids
    extra_visits = visit_appt_ids - set(completed_appts.keys())
    checks.append(
        ValidationCheckResult(
            name="7. Completed appointments 1-to-1 with OPD visits",
            passed=len(missing_visits) == 0 and len(extra_visits) == 0 and len(visits) == len(completed_appts),
            details=(
                f"Matched {len(visits)} completed appointments with {len(visits)} OPD visits; 0 visits for cancelled/no-show/pending."
                if not missing_visits and not extra_visits and len(visits) == len(completed_appts)
                else f"Missing visits: {len(missing_visits)}, Invalid visits: {len(extra_visits)}"
            ),
        )
    )

    # 8. Zero future appointments with completed status or opd_visit
    future_completed = [
        ap.appointment_code
        for ap in appointments
        if ap.appointment_date > ref_date and (ap.booking_status == "completed" or ap.id in visit_appt_ids)
    ]
    checks.append(
        ValidationCheckResult(
            name="8. No future completed appointments/visits",
            passed=len(future_completed) == 0,
            details=(
                "All future appointments remain uncompleted with zero OPD visits."
                if not future_completed
                else f"{len(future_completed)} future appointments improperly marked completed"
            ),
        )
    )

    # 9. Visit timing consistency
    timing_errors = [
        v.visit_code
        for v in visits
        if (
            v.consultation_start_time < v.check_in_time
            or v.consultation_end_time <= v.consultation_start_time
            or v.waiting_time_minutes < 0
            or v.appointment_delay_minutes < 0
            or v.consultation_duration_minutes <= 0
        )
    ]
    checks.append(
        ValidationCheckResult(
            name="9. OPD visit timing consistency",
            passed=len(timing_errors) == 0,
            details=(
                "Check-in, consultation start/end, waiting time, and delays are consistent."
                if not timing_errors
                else f"{len(timing_errors)} visits failed timing checks"
            ),
        )
    )

    # 10. Every opd_visit has exactly 1 visit_vitals row with systolic > diastolic and synthetic note
    vitals_by_visit = {vt.visit_id: vt for vt in vitals}
    vital_errors = [
        v.visit_code
        for v in visits
        if (
            v.id not in vitals_by_visit
            or vitals_by_visit[v.id].systolic_bp <= vitals_by_visit[v.id].diastolic_bp
            or not vitals_by_visit[v.id].is_synthetic
            or prefix not in vitals_by_visit[v.id].notes
        )
    ]
    checks.append(
        ValidationCheckResult(
            name="10. Synthetic vitals completeness & validity",
            passed=len(vital_errors) == 0 and len(vitals) == len(visits),
            details=(
                f"All {len(visits)} OPD visits have valid synthetic vital records."
                if not vital_errors and len(vitals) == len(visits)
                else f"{len(vital_errors)} visits missing or invalid vitals"
            ),
        )
    )

    # 11. Diagnoses, prescriptions, and lab_orders synthetic markers and patient/doctor match
    clinical_errors: list[str] = []
    for dg in diagnoses:
        v = visit_by_id.get(dg.visit_id)
        if not v or not dg.is_synthetic or prefix not in dg.notes or dg.patient_id != v.patient_id or dg.doctor_id != v.doctor_id:
            clinical_errors.append(dg.diagnosis_code)
    for pr in prescriptions:
        v = visit_by_id.get(pr.visit_id)
        if not v or not pr.is_synthetic or prefix not in pr.instructions or pr.patient_id != v.patient_id or pr.doctor_id != v.doctor_id:
            clinical_errors.append(pr.prescription_code)
    for lo in lab_orders:
        v = visit_by_id.get(lo.visit_id)
        if (
            not v
            or not lo.is_synthetic
            or lo.patient_id != v.patient_id
            or lo.doctor_id != v.doctor_id
            or not lo.sample_id
            or not lo.report_access_password
            or not lo.bill_receipt_number
        ):
            clinical_errors.append(lo.lab_order_code)
    checks.append(
        ValidationCheckResult(
            name="11. Synthetic clinical records consistency",
            passed=len(clinical_errors) == 0,
            details=(
                "All diagnoses, prescriptions, and lab orders are marked synthetic and match visit patient/doctor."
                if not clinical_errors
                else f"{len(clinical_errors)} clinical records failed checks"
            ),
        )
    )

    # 12. Every active department and doctor has available future slots
    future_avail_by_doc: dict[int, int] = defaultdict(int)
    future_avail_by_dept: dict[int, int] = defaultdict(int)
    for sl in slots:
        if sl.slot_date > ref_date and sl.status == "available":
            future_avail_by_doc[sl.doctor_id] += 1
            future_avail_by_dept[sl.department_id] += 1
    docs_without_future = [d.doctor_code for d in doctors if d.is_active and future_avail_by_doc[d.id] == 0]
    depts_without_future = [d.name for d in departments if d.is_active and future_avail_by_dept[d.id] == 0]
    active_docs = sum(1 for d in doctors if d.is_active)
    active_depts = sum(1 for d in departments if d.is_active)
    checks.append(
        ValidationCheckResult(
            name="12. Future available slots per doctor & department",
            passed=len(docs_without_future) == 0 and len(depts_without_future) == 0,
            details=(
                f"All {active_docs} active doctors and {active_depts} active departments have bookable future slots."
                if not docs_without_future and not depts_without_future
                else f"Missing future slots - doctors: {docs_without_future}, depts: {depts_without_future}"
            ),
        )
    )

    # 13. Financial values > 0 and currency == NPR
    fin_errors = (
        [d.doctor_code for d in doctors if d.consultation_fee_npr <= 0 or d.currency != "NPR"]
        + [v.visit_code for v in visits if v.consultation_fee_npr <= 0 or v.currency != "NPR"]
        + [lo.lab_order_code for lo in lab_orders if lo.test_fee_npr <= 0 or lo.currency != "NPR"]
        + [hp.package_code for hp in health_packages if hp.price_npr <= 0 or hp.currency != "NPR"]
    )
    checks.append(
        ValidationCheckResult(
            name="13. NPR financial values validity",
            passed=len(fin_errors) == 0,
            details=(
                "All doctor, consultation, lab, and health package fees are positive and denominated in NPR."
                if not fin_errors
                else f"{len(fin_errors)} records have invalid fee or currency"
            ),
        )
    )

    # 14. Patient registration_date <= appointment_date and booking_timestamp <= appointment_datetime
    chronology_errors: list[str] = []
    for ap in appointments:
        pat = pat_by_id.get(ap.patient_id)
        if pat and pat.registration_date > ap.appointment_date:
            chronology_errors.append(f"{ap.appointment_code}: appt before registration")
        appt_dt = datetime.combine(ap.appointment_date, ap.appointment_time)
        if ap.booking_timestamp > appt_dt:
            chronology_errors.append(f"{ap.appointment_code}: booked after appointment time")
    checks.append(
        ValidationCheckResult(
            name="14. Registration & booking chronology",
            passed=len(chronology_errors) == 0,
            details=(
                "All appointment dates and booking timestamps obey patient registration and slot chronology."
                if not chronology_errors
                else f"{len(chronology_errors)} chronology errors (e.g., {chronology_errors[0]})"
            ),
        )
    )

    agent_samples = run_agent_demo_queries(session, config)
    all_passed = all(c.passed for c in checks)
    return ValidationReport(
        passed=all_passed,
        checks=checks,
        table_counts=table_counts,
        agent_query_samples=agent_samples,
    )


def run_agent_demo_queries(session: Session, config: GeneratorConfig) -> dict[str, Any]:
    """Execute representative queries used by both External Booking and Internal OPD Agents."""
    marker = config.demo_source_marker
    ref_date = config.reference_date

    # --- External Booking Agent Queries ---
    symptom_sample = session.execute(
        select(SymptomDepartmentMapping.symptom_keyword, Department.name)
        .join(Department, SymptomDepartmentMapping.department_id == Department.id)
        .where(
            SymptomDepartmentMapping.data_source == marker,
            SymptomDepartmentMapping.symptom_keyword.in_(["chest pain", "migraine", "skin rash"]),
        )
    ).all()

    future_slots_sample = session.execute(
        select(
            Department.name,
            Doctor.full_name,
            AppointmentSlot.slot_date,
            AppointmentSlot.start_time,
        )
        .join(Doctor, AppointmentSlot.doctor_id == Doctor.id)
        .join(Department, AppointmentSlot.department_id == Department.id)
        .where(
            AppointmentSlot.data_source == marker,
            AppointmentSlot.slot_date > ref_date,
            AppointmentSlot.status == "available",
        )
        .order_by(AppointmentSlot.slot_date, AppointmentSlot.start_time)
        .limit(5)
    ).all()

    history_sample = session.execute(
        select(
            Patient.patient_code,
            Patient.full_name,
            PatientMedicalHistory.condition_name,
            PatientMedicalHistory.known_allergies,
            PatientMedicalHistory.current_medications,
        )
        .join(Patient, PatientMedicalHistory.patient_id == Patient.id)
        .where(PatientMedicalHistory.data_source == marker)
        .limit(3)
    ).all()

    pkg_sample = session.execute(
        select(
            HealthPackage.package_code,
            HealthPackage.name,
            HealthPackage.price_npr,
            HealthPackage.savings_npr,
        )
        .where(HealthPackage.data_source == marker, HealthPackage.is_active.is_(True))
        .order_by(HealthPackage.id.asc())
        .limit(5)
    ).all()

    lab_report_sample = session.execute(
        select(
            LabOrder.sample_id,
            LabOrder.report_access_password,
            LabOrder.bill_receipt_number,
            LabOrder.test_name,
            LabOrder.order_status,
            LabOrder.result_summary,
        )
        .where(LabOrder.data_source == marker, LabOrder.order_status == "completed")
        .order_by(LabOrder.id.asc())
        .limit(3)
    ).all()

    # --- Internal OPD Monitoring Agent Queries ---
    today_status_rows = session.execute(
        select(Appointment.booking_status, func.count(Appointment.id))
        .where(
            Appointment.data_source == marker,
            Appointment.appointment_date == ref_date,
        )
        .group_by(Appointment.booking_status)
    ).all()
    today_status_counts = {status: int(cnt) for status, cnt in today_status_rows}

    today_revenue_npr = session.execute(
        select(func.coalesce(func.sum(OpdVisit.consultation_fee_npr), 0))
        .where(OpdVisit.data_source == marker, OpdVisit.visit_date == ref_date)
    ).scalar_one()

    total_opd_revenue_npr = session.execute(
        select(func.coalesce(func.sum(OpdVisit.consultation_fee_npr), 0))
        .where(OpdVisit.data_source == marker)
    ).scalar_one()

    dept_perf_rows = session.execute(
        select(
            Department.name,
            func.count(OpdVisit.id),
            func.coalesce(func.sum(OpdVisit.consultation_fee_npr), 0),
            func.coalesce(func.avg(OpdVisit.waiting_time_minutes), 0),
        )
        .join(OpdVisit, OpdVisit.department_id == Department.id)
        .where(OpdVisit.data_source == marker)
        .group_by(Department.name)
        .order_by(func.count(OpdVisit.id).desc())
    ).all()

    channel_rows = session.execute(
        select(Appointment.booking_channel, func.count(Appointment.id))
        .where(Appointment.data_source == marker)
        .group_by(Appointment.booking_channel)
        .order_by(func.count(Appointment.id).desc())
    ).all()

    waiting_queue_rows = session.execute(
        select(
            Patient.full_name,
            Department.name,
            Appointment.check_in_time,
        )
        .join(Patient, Appointment.patient_id == Patient.id)
        .join(Department, Appointment.department_id == Department.id)
        .where(
            Appointment.data_source == marker,
            Appointment.appointment_date == ref_date,
            Appointment.booking_status == "checked_in",
        )
        .order_by(Appointment.check_in_time.asc())
        .limit(5)
    ).all()

    return {
        "external_booking_agent": {
            "symptom_triage_sample": [
                {"symptom": sym, "department": dept} for sym, dept in symptom_sample
            ],
            "next_available_slots_sample": [
                {
                    "department": dept,
                    "doctor": doc,
                    "date": str(s_date),
                    "time": str(s_time),
                }
                for dept, doc, s_date, s_time in future_slots_sample
            ],
            "patient_history_sample": [
                {
                    "patient_code": p_code,
                    "patient_name": p_name,
                    "condition": cond,
                    "allergies": allergy,
                    "medications": meds,
                }
                for p_code, p_name, cond, allergy, meds in history_sample
            ],
            "health_packages_sample": [
                {
                    "package_code": code,
                    "name": name,
                    "price_npr": float(price or 0),
                    "savings_npr": float(sav) if sav is not None else None,
                }
                for code, name, price, sav in pkg_sample
            ],
            "lab_report_sid_lookup_sample": [
                {
                    "sid": sid,
                    "password": pwd,
                    "bill_receipt": bill,
                    "test_name": t_name,
                    "status": status,
                    "result_summary": res,
                }
                for sid, pwd, bill, t_name, status, res in lab_report_sample
            ],
        },
        "internal_monitoring_agent": {
            "reference_date": str(ref_date),
            "daily_opd_status_counts": today_status_counts,
            "daily_opd_revenue_npr": float(today_revenue_npr or 0),
            "total_opd_revenue_npr": float(total_opd_revenue_npr or 0),
            "department_performance": [
                {
                    "department": dept,
                    "completed_visits": int(cnt),
                    "revenue_npr": float(rev or 0),
                    "avg_waiting_minutes": round(float(avg_wait or 0), 1),
                }
                for dept, cnt, rev, avg_wait in dept_perf_rows
            ],
            "booking_channel_distribution": {ch: int(cnt) for ch, cnt in channel_rows},
            "waiting_patients_today": [
                {
                    "patient": p_name,
                    "department": dept,
                    "checked_in_at": str(chk),
                }
                for p_name, dept, chk in waiting_queue_rows
            ],
        },
    }


def print_validation_report(report: ValidationReport) -> None:
    """Print a concise human-readable validation summary."""
    print("\n=== Demo Data Validation Report ===")
    for check in report.checks:
        tag = "PASS" if check.passed else "FAIL"
        print(f"  [{tag}] {check.name}: {check.details}")
    print("\n=== Table Counts ===")
    for tbl, cnt in report.table_counts.items():
        print(f"  - {tbl}: {cnt}")


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(
        description="Validate generated Hospital OPD demo records and run agent smoke queries."
    )
    parser.add_argument("--connection", help="Laravel-style DB connection name.")
    parser.add_argument("--database", help="Override target database name (or SQLite file path).")
    parser.add_argument("--reference-date", help="Reference date (YYYY-MM-DD).")
    parser.add_argument("--marker", help="Demo data_source marker.")
    parser.add_argument(
        "--allow-prod-name",
        action="store_true",
        help="Allow running even if database name contains 'prod' or 'production'.",
    )
    args = parser.parse_args(argv)

    ref_date = date.fromisoformat(args.reference_date) if args.reference_date else None
    cfg = GeneratorConfig.from_env(
        connection=args.connection,
        database=args.database,
        reference_date=ref_date,
        demo_source_marker=args.marker,
        allow_production_db=args.allow_prod_name,
    )
    engine = get_hospital_engine(
        cfg.connection,
        database=cfg.database,
        allow_production_db=cfg.allow_production_db,
    )
    test_connection(engine)

    with session_scope(engine) as session:
        report = validate_demo_data(session, cfg)
        print_validation_report(report)
        if not report.passed:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
