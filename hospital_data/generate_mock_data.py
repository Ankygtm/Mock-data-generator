"""Reproducible synthetic Hospital OPD data generator for Agentic AI demos."""

from __future__ import annotations

import argparse
import json
import logging
import random
import re
import sys
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select
from sqlalchemy.orm import Session

from hospital_data.api.auth import hash_password
from hospital_data.cleanup import cleanup_demo_data, count_demo_records
from hospital_data.config import GeneratorConfig
from hospital_data.database import get_hospital_engine, init_schema, session_scope, test_connection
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
)
from hospital_data.seed_data import (
    BLOOD_GROUPS_WEIGHTED,
    BOOKING_CHANNELS_WEIGHTED,
    CANCELLATION_REASONS,
    DEPARTMENTS_CATALOG,
    FEMALE_FIRST_NAMES,
    KATHMANDU_VALLEY_LOCATIONS,
    KNOWN_ALLERGIES_POOL,
    MALE_FIRST_NAMES,
    MEDICAL_CONDITIONS_CATALOG,
    NEPALI_SURNAMES,
    SYMPTOM_DEPARTMENT_MAPPINGS,
    get_clinical_catalog_for_department,
    parse_nepal_location,
)
from hospital_data.validator import print_validation_report, validate_demo_data

logger = logging.getLogger(__name__)

_DAY_NAMES = {
    0: "Monday",
    1: "Tuesday",
    2: "Wednesday",
    3: "Thursday",
    4: "Friday",
    5: "Saturday",
    6: "Sunday",
}


def _weighted_choice(rng: random.Random, weighted_items: list[tuple[str, float]]) -> str:
    items = [item for item, _ in weighted_items]
    weights = [weight for _, weight in weighted_items]
    return rng.choices(items, weights=weights, k=1)[0]


def _round_to_50(amount: int) -> Decimal:
    rounded = int(round(amount / 50.0) * 50)
    return Decimal(f"{max(rounded, 500)}.00")


def _generate_time_slots(
    start_t: time,
    end_t: time,
    duration_minutes: int,
) -> list[tuple[time, time]]:
    """Split an OPD session window into non-overlapping fixed-duration slots."""
    slots: list[tuple[time, time]] = []
    anchor = date(2000, 1, 1)
    cursor = datetime.combine(anchor, start_t)
    end_dt = datetime.combine(anchor, end_t)
    step = timedelta(minutes=duration_minutes)
    while cursor + step <= end_dt:
        nxt = cursor + step
        slots.append((cursor.time(), nxt.time()))
        cursor = nxt
    return slots


def _normalize_dept_name(name: str) -> str:
    s = name.lower().replace("&", " and ")
    s = re.sub(r"^department\s+of\s+", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _contains_phrase(text: str, phrase: str) -> bool:
    """Return True when `phrase` appears on whole-word boundaries inside `text`."""
    return bool(re.search(rf"\b{re.escape(phrase)}\b", text))


def _match_department(
    raw_name: str,
    departments: list[Department],
    require_active: bool = False,
) -> Optional[Department]:
    """Match a department name or alias to an existing Department row."""
    pool = [d for d in departments if (d.is_active or not require_active)]
    norm_target = _normalize_dept_name(raw_name)
    if not norm_target or not pool:
        return None

    for d in pool:
        if _normalize_dept_name(d.name) == norm_target:
            return d

    alias_keywords: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
        (("general medicine", "internal medicine"), ("internal medicine", "general medicine")),
        (("cardiology", "cardiac"), ("cardiology", "cardio")),
        (("orthopedics", "orthopaedic"), ("orthopaedic", "orthopedic", "joint", "spine")),
        (
            ("pediatrics", "paediatrics", "child"),
            ("paediatrics", "pediatrics", "paediatric", "pediatric", "neonatology"),
        ),
        (("dermatology", "skin"), ("dermato", "dermatology", "cosmetology")),
        (
            ("gynecology", "gynaecology", "obstetrics"),
            ("obstetrics and gynaecology", "gynaecology", "gynecology"),
        ),
        (("ent", "ear nose throat", "otolaryngology"), ("ent", "otolaryngology", "head and neck")),
        (("neurology", "neuro"), ("neurology", "neurosciences")),
        (("oncology", "cancer"), ("medical oncology", "oncology", "hematology")),
        (
            ("gastroenterology", "liver", "digestive"),
            ("gastroenterology", "digestive", "hepato", "liver"),
        ),
        (("nephrology", "kidney", "renal"), ("nephrology", "urology")),
        (("urology",), ("urology",)),
        (("pulmonology", "respiratory", "chest"), ("pulmonary",)),
        (("psychiatry", "psychology", "mental"), ("psychiatry",)),
        (("ophthalmology", "eye"), ("ophthalmology",)),
        (("dentistry", "dental"), ("dentistry",)),
        (("physiotherapy", "rehabilitation"), ("physiotherapy",)),
    ]
    for src_keys, dst_keys in alias_keywords:
        if any(_contains_phrase(norm_target, k) for k in src_keys):
            for dk in dst_keys:
                for d in pool:
                    if _contains_phrase(_normalize_dept_name(d.name), dk):
                        return d

    # Token overlap fallback
    target_tokens = set(norm_target.split())
    best_dept: Optional[Department] = None
    best_score = 0.0
    for d in pool:
        d_tokens = set(_normalize_dept_name(d.name).split())
        if not d_tokens:
            continue
        overlap = len(target_tokens & d_tokens) / max(len(target_tokens | d_tokens), 1)
        if overlap > best_score and overlap >= 0.4:
            best_score = overlap
            best_dept = d
    return best_dept


def _load_scraped_data(config: GeneratorConfig) -> Optional[dict[str, Any]]:
    if not config.use_scraped_data:
        return None
    if not config.scraped_data_path.is_file():
        logger.warning(
            "Scraped data file not found at %s; falling back to static catalog.",
            config.scraped_data_path,
        )
        return None
    return json.loads(config.scraped_data_path.read_text(encoding="utf-8"))


def generate_departments(
    session: Session,
    config: GeneratorConfig,
    scraped_data: Optional[dict[str, Any]] = None,
) -> tuple[list[Department], dict[str, dict[str, Any]]]:
    """Create OPD departments from scraped Nepal Mediciti data or static fallback."""
    departments: list[Department] = []
    catalog_by_name: dict[str, dict[str, Any]] = {}

    if scraped_data and scraped_data.get("departments"):
        seen_names: set[str] = set()
        for idx, item in enumerate(scraped_data["departments"], start=1):
            name = item["name"].strip()[:100]
            if not name or name.lower() in seen_names:
                continue
            seen_names.add(name.lower())
            dept = Department(
                department_code=f"NMC-DEPT-{idx:03d}",
                name=name,
                description=item.get("description") or f"Department of {name} at Nepal Mediciti.",
                is_active=True,
                data_source=config.demo_source_marker,
            )
            session.add(dept)
            departments.append(dept)
            catalog_by_name[dept.name] = get_clinical_catalog_for_department(dept.name)
    else:
        for spec in DEPARTMENTS_CATALOG[: config.num_departments]:
            dept = Department(
                department_code=spec["code"],
                name=spec["name"],
                description=spec["description"],
                is_active=True,
                data_source=config.demo_source_marker,
            )
            session.add(dept)
            departments.append(dept)
            catalog_by_name[spec["name"]] = spec

    session.flush()
    return departments, catalog_by_name


def generate_health_packages(
    session: Session,
    config: GeneratorConfig,
    scraped_data: Optional[dict[str, Any]] = None,
) -> list[HealthPackage]:
    """Create wellness health checkup packages from scraped Nepal Mediciti data."""
    packages: list[HealthPackage] = []
    seen_names: set[str] = set()

    if scraped_data and scraped_data.get("health_packages"):
        for idx, item in enumerate(scraped_data["health_packages"], start=1):
            name = str(item.get("name") or "").strip()[:150]
            price = item.get("price_npr")
            if not name or not price or name.lower() in seen_names:
                continue
            seen_names.add(name.lower())
            orig = item.get("original_price_npr")
            sav = item.get("savings_npr")
            tests_list = item.get("included_tests") or []
            included_tests_text = "; ".join(str(t).strip() for t in tests_list if str(t).strip()) or None
            pkg = HealthPackage(
                package_code=f"NMC-PKG-{idx:03d}",
                name=name,
                description=str(item.get("description") or name),
                included_tests=included_tests_text,
                price_npr=Decimal(f"{int(price)}.00"),
                original_price_npr=Decimal(f"{int(orig)}.00") if orig else None,
                savings_npr=Decimal(f"{int(sav)}.00") if sav else None,
                currency=config.currency,
                is_active=True,
                source_url=str(item.get("url") or "")[:255] or None,
                data_source=config.demo_source_marker,
            )
            session.add(pkg)
            packages.append(pkg)
    else:
        fallback_pkgs = [
            ("Basic Health Package", 8500, 11300, 2800, "Essential screening with CBC, Lipid Profile, LFT, RFT."),
            ("Comprehensive Health Package", 13600, 18100, 4500, "Whole-body preventive health evaluation."),
            ("Standard Cardiac Checkup Package", 8700, 11600, 2900, "Preventive cardiovascular screening package."),
        ]
        for idx, (name, price, orig, sav, desc) in enumerate(fallback_pkgs, start=1):
            pkg = HealthPackage(
                package_code=f"PKG-{idx:03d}",
                name=name,
                description=desc,
                price_npr=Decimal(f"{price}.00"),
                original_price_npr=Decimal(f"{orig}.00"),
                savings_npr=Decimal(f"{sav}.00"),
                currency=config.currency,
                is_active=True,
                data_source=config.demo_source_marker,
            )
            session.add(pkg)
            packages.append(pkg)

    session.flush()
    return packages


def _append_curated_symptom_mappings(
    session: Session,
    departments: list[Department],
    config: GeneratorConfig,
    seen_keywords: set[str],
    start_counter: int,
) -> tuple[list[SymptomDepartmentMapping], int]:
    """Build and add missing SymptomDepartmentMapping rows from SYMPTOM_DEPARTMENT_MAPPINGS."""
    added: list[SymptomDepartmentMapping] = []
    counter = start_counter
    for item in SYMPTOM_DEPARTMENT_MAPPINGS:
        dept = _match_department(item["department"], departments, require_active=True)
        if dept is None and item.get("fallback_department"):
            dept = _match_department(item["fallback_department"], departments, require_active=True)
        if dept is None:
            continue
        kw = item["keyword"].strip()[:120]
        if not kw or kw.lower() in seen_keywords:
            continue
        seen_keywords.add(kw.lower())
        counter += 1
        mapping = SymptomDepartmentMapping(
            mapping_code=f"SYM-{counter:03d}",
            symptom_keyword=kw,
            department_id=dept.id,
            priority_weight=item["weight"],
            notes=f"{config.synthetic_note_prefix} {item['notes']}",
            data_source=config.demo_source_marker,
        )
        session.add(mapping)
        added.append(mapping)
    return added, counter


_SCRAPED_SYMPTOM_HEURISTICS: list[tuple[tuple[str, ...], str]] = [
    (("heart", "chest", "bp", "hypertension", "palpitation", "cardiac"), "Cardiology"),
    (("headache", "migraine", "seizure", "stroke", "vertigo", "dizz", "numb", "tremor"), "Neurology"),
    (("joint", "knee", "back", "spine", "fracture", "bone", "shoulder", "arthritis"), "Orthopedics"),
    (("child", "baby", "infant", "neonat", "pediat"), "Pediatrics"),
    (("skin", "rash", "acne", "eczema", "hair", "itch", "psoriasis"), "Dermatology"),
    (("menstru", "pregnan", "pelvic", "ovary", "pcos", "breast"), "Gynecology"),
    (("ear", "nose", "throat", "sinus", "tonsil", "hearing", "voice"), "ENT"),
    (("stomach", "abdom", "liver", "jaundice", "acid", "constipat", "diarr"), "Gastroenterology"),
    (("kidney", "urin", "renal", "prostate"), "Nephrology"),
    (("eye", "vision", "cataract"), "Ophthalmology"),
    (("tooth", "teeth", "dental", "gum"), "Dentistry"),
    (("cough", "asthma", "breath", "lung", "sleep apnea"), "Pulmonology"),
    (("anxiety", "depress", "insomnia", "stress"), "Psychiatry"),
]


def _resolve_scraped_symptom_dept_hint(symptom_keyword: str) -> str:
    kw_low = symptom_keyword.lower()
    for keys, dept_hint in _SCRAPED_SYMPTOM_HEURISTICS:
        if any(k in kw_low for k in keys):
            return dept_hint
    return "General Medicine"


def generate_symptom_mappings(
    session: Session,
    departments: list[Department],
    config: GeneratorConfig,
    scraped_data: Optional[dict[str, Any]] = None,
) -> list[SymptomDepartmentMapping]:
    """Create symptom-to-department routing records mapped to active departments."""
    seen_keywords: set[str] = set()
    mappings, counter = _append_curated_symptom_mappings(
        session, departments, config, seen_keywords, start_counter=0
    )

    if scraped_data:
        scraped_symptoms = scraped_data.get("sitemap_catalogs", {}).get("symptoms", [])
        for sym_item in scraped_symptoms[:80]:
            kw = str(sym_item.get("name") or "").strip()[:120]
            if not kw or kw.lower() in seen_keywords:
                continue
            target_hint = _resolve_scraped_symptom_dept_hint(kw)
            dept = _match_department(target_hint, departments, require_active=True)
            if dept is None:
                continue
            seen_keywords.add(kw.lower())
            counter += 1
            mapping = SymptomDepartmentMapping(
                mapping_code=f"SYM-{counter:03d}",
                symptom_keyword=kw,
                department_id=dept.id,
                priority_weight=7,
                notes=f"{config.synthetic_note_prefix} Nepal Mediciti symptom routing.",
                data_source=config.demo_source_marker,
            )
            session.add(mapping)
            mappings.append(mapping)

    session.flush()
    return mappings


def sync_symptom_mappings(session: Session, config: GeneratorConfig) -> tuple[int, int]:
    """Idempotently insert missing mappings and reconcile drifted department_ids."""
    departments = list(
        session.execute(select(Department).where(Department.is_active.is_(True))).scalars().all()
    )
    existing = list(session.execute(select(SymptomDepartmentMapping)).scalars().all())
    existing_by_kw = {
        m.symptom_keyword.strip().lower(): m for m in existing if m.symptom_keyword
    }
    seen_keywords = set(existing_by_kw.keys())
    max_num = 0
    for m in existing:
        match = re.search(r"(\d+)$", m.mapping_code or "")
        if match:
            max_num = max(max_num, int(match.group(1)))

    updated = 0
    curated_kws: set[str] = set()
    for item in SYMPTOM_DEPARTMENT_MAPPINGS:
        kw = item["keyword"].strip()[:120]
        if not kw:
            continue
        kw_low = kw.lower()
        curated_kws.add(kw_low)
        row = existing_by_kw.get(kw_low)
        if row is None:
            continue
        dept = _match_department(item["department"], departments, require_active=True)
        if dept is None and item.get("fallback_department"):
            dept = _match_department(item["fallback_department"], departments, require_active=True)
        if dept is not None and row.department_id != dept.id:
            row.department_id = dept.id
            updated += 1

    for kw_low, row in existing_by_kw.items():
        if kw_low in curated_kws:
            continue
        if "Nepal Mediciti symptom routing." in (row.notes or ""):
            target_hint = _resolve_scraped_symptom_dept_hint(row.symptom_keyword or "")
            dept = _match_department(target_hint, departments, require_active=True)
            if dept is not None and row.department_id != dept.id:
                row.department_id = dept.id
                updated += 1

    added, _ = _append_curated_symptom_mappings(
        session, departments, config, seen_keywords, start_counter=max_num
    )
    session.flush()
    return len(added), updated


def generate_doctors(
    session: Session,
    rng: random.Random,
    departments: list[Department],
    catalog_by_name: dict[str, dict[str, Any]],
    config: GeneratorConfig,
    scraped_data: Optional[dict[str, Any]] = None,
    doctors_limit: Optional[int] = None,
) -> tuple[list[Doctor], dict[int, dict[str, Any]]]:
    """Create doctors from scraped Nepal Mediciti profiles or synthetic fallback."""
    doctors: list[Doctor] = []
    scraped_schedule_by_doc_id: dict[int, dict[str, Any]] = {}

    if scraped_data and scraped_data.get("doctors"):
        scraped_docs = list(scraped_data["doctors"])
        if doctors_limit is not None and doctors_limit > 0:
            scraped_docs = scraped_docs[:doctors_limit]

        doc_count_by_dept: dict[int, int] = defaultdict(int)
        used_names: set[str] = set()
        next_dept_idx = len(departments) + 1

        for idx, doc_item in enumerate(scraped_docs, start=1):
            raw_dept = str(doc_item.get("department") or "Internal Medicine").strip()
            dept = _match_department(raw_dept, departments, require_active=False)
            if dept is None:
                dept = Department(
                    department_code=f"NMC-DEPT-{next_dept_idx:03d}",
                    name=raw_dept[:100],
                    description=f"Department of {raw_dept} at Nepal Mediciti.",
                    is_active=True,
                    data_source=config.demo_source_marker,
                )
                session.add(dept)
                session.flush()
                departments.append(dept)
                catalog_by_name[dept.name] = get_clinical_catalog_for_department(dept.name)
                next_dept_idx += 1

            full_name = str(doc_item.get("name") or f"Dr. Specialist {idx}").strip()[:120]
            if full_name in used_names:
                full_name = f"{full_name[:100]} ({idx})"
            used_names.add(full_name)

            designation = str(doc_item.get("designation") or "Consultant").strip()[:120]
            desig_low = designation.lower()
            if any(k in desig_low for k in ("hod", "principal", "director", "chief")):
                experience = rng.randint(16, 25)
                fee = _round_to_50(rng.randint(1350, 1550))
            elif "senior" in desig_low or "prof" in desig_low:
                experience = rng.randint(11, 18)
                fee = _round_to_50(rng.randint(1100, 1300))
            elif "consultant" in desig_low:
                experience = rng.randint(6, 12)
                fee = _round_to_50(rng.randint(850, 1050))
            else:
                experience = rng.randint(4, 9)
                fee = _round_to_50(rng.randint(650, 850))

            focus_list = doc_item.get("area_of_focus") or []
            qual_list = doc_item.get("qualifications") or []
            interests_list = doc_item.get("clinical_interests") or []
            lang_list = doc_item.get("languages") or []
            specialization = (", ".join(focus_list) if focus_list else dept.name)[:255]
            qualification = (", ".join(qual_list) if qual_list else "MBBS, Specialist")[:255]
            profile_url = str(doc_item.get("profile_url") or "")[:255] or None
            biography = str(doc_item.get("biography") or "").strip() or None
            clinical_interests = (
                ", ".join(str(x).strip() for x in interests_list if str(x).strip()) or None
            )
            languages_spoken = (
                ", ".join(str(x).strip() for x in lang_list if str(x).strip())[:255] or None
            )

            doctor = Doctor(
                doctor_code=f"NMC-DOC-{idx:03d}",
                full_name=full_name,
                department_id=dept.id,
                designation=designation,
                specialization=specialization,
                qualification=qualification,
                years_of_experience=experience,
                consultation_fee_npr=fee,
                currency=config.currency,
                is_active=True,
                profile_url=profile_url,
                biography=biography,
                clinical_interests=clinical_interests,
                languages_spoken=languages_spoken,
                data_source=config.demo_source_marker,
            )
            session.add(doctor)
            session.flush()
            doctors.append(doctor)
            doc_count_by_dept[dept.id] += 1
            if doc_item.get("appointment_schedule"):
                scraped_schedule_by_doc_id[doctor.id] = doc_item["appointment_schedule"]

        # Mark departments with 0 listed doctors inactive so active departments always have bookable slots
        for dept in departments:
            dept.is_active = doc_count_by_dept[dept.id] > 0

        session.flush()
        return doctors, scraped_schedule_by_doc_id

    used_names_fb: set[str] = set()
    for idx in range(config.num_doctors):
        dept = departments[idx % len(departments)]
        dept_spec = catalog_by_name[dept.name]

        while True:
            is_female = (idx % 2 == 1) if "gynec" in dept.name.lower() or "gynaec" in dept.name.lower() else rng.random() < 0.42
            first = rng.choice(FEMALE_FIRST_NAMES if is_female else MALE_FIRST_NAMES)
            last = rng.choice(NEPALI_SURNAMES)
            full_name = f"Dr. {first} {last}"
            if full_name not in used_names_fb:
                used_names_fb.add(full_name)
                break

        experience = rng.randint(4, 24)
        min_fee, max_fee = dept_spec["fee_range_npr"]
        ratio = min(max((experience - 4) / 20.0, 0.0), 1.0)
        raw_fee = int(min_fee + ratio * (max_fee - min_fee) + rng.randint(-50, 50))
        clamped_fee = max(min_fee, min(max_fee, raw_fee))

        doctor = Doctor(
            doctor_code=f"DOC-{idx + 1:03d}",
            full_name=full_name,
            department_id=dept.id,
            designation="Consultant",
            specialization=rng.choice(dept_spec["specializations"]),
            qualification=rng.choice(dept_spec["qualifications"]),
            years_of_experience=experience,
            consultation_fee_npr=_round_to_50(clamped_fee),
            currency=config.currency,
            is_active=True,
            data_source=config.demo_source_marker,
        )
        session.add(doctor)
        doctors.append(doctor)

    session.flush()
    return doctors, scraped_schedule_by_doc_id


def generate_patients(
    session: Session,
    rng: random.Random,
    config: GeneratorConfig,
) -> list[Patient]:
    """Create fictional Kathmandu Valley patients with strictly non-real contacts."""
    patients: list[Patient] = []
    ref_date = config.reference_date

    for idx in range(config.num_patients):
        seq = idx + 1
        age_roll = rng.random()
        if age_roll < 0.12:
            age_years = rng.randint(2, 15)
            gender = rng.choice(["Male", "Female"])
        elif age_roll < 0.80:
            age_years = rng.randint(18, 59)
            gender = rng.choices(["Female", "Male", "Other"], weights=[0.50, 0.48, 0.02], k=1)[0]
        else:
            age_years = rng.randint(60, 82)
            gender = rng.choice(["Male", "Female"])

        if gender == "Female":
            first = rng.choice(FEMALE_FIRST_NAMES)
        elif gender == "Male":
            first = rng.choice(MALE_FIRST_NAMES)
        else:
            first = rng.choice(MALE_FIRST_NAMES + FEMALE_FIRST_NAMES)
        last = rng.choice(NEPALI_SURNAMES)
        full_name = f"{first} {last}"

        dob = ref_date - timedelta(days=age_years * 365 + rng.randint(0, 364))
        municipality, locality, w_min, w_max = rng.choice(KATHMANDU_VALLEY_LOCATIONS)
        ward = rng.randint(w_min, w_max)
        address = f"Ward {ward}, {locality}, {municipality}, Kathmandu Valley"

        # ~30% new patients registered recently; ~70% returning registered before history window
        if rng.random() < 0.30:
            reg_type = "new"
            days_ago = rng.randint(0, min(10, config.historical_days))
            reg_date = ref_date - timedelta(days=days_ago)
        else:
            reg_type = "returning"
            min_days_ago = config.historical_days + 15
            max_days_ago = config.historical_days + 730
            reg_date = ref_date - timedelta(days=rng.randint(min_days_ago, max_days_ago))

        if reg_date <= dob:
            reg_date = dob + timedelta(days=365)
        if reg_date > ref_date:
            reg_date = ref_date

        patient = Patient(
            patient_code=f"PAT-{seq:04d}",
            full_name=full_name,
            date_of_birth=dob,
            gender=gender,
            phone_number=f"+977-98000-{seq:05d}",
            email=f"patient.{seq:04d}@demo.hospital.example",
            address=address,
            municipality=municipality,
            location_area=locality,
            blood_group=_weighted_choice(rng, BLOOD_GROUPS_WEIGHTED),
            registration_date=reg_date,
            registration_type=reg_type,
            data_source=config.demo_source_marker,
        )
        session.add(patient)
        patients.append(patient)

    session.flush()
    return patients


def generate_medical_histories(
    session: Session,
    rng: random.Random,
    patients: list[Patient],
    config: GeneratorConfig,
) -> tuple[list[PatientMedicalHistory], dict[int, set[str]], dict[int, bool]]:
    """Generate varied patient medical histories, tracking allergies and hypertension."""
    histories: list[PatientMedicalHistory] = []
    allergy_tags_by_patient: dict[int, set[str]] = defaultdict(set)
    hypertension_by_patient: dict[int, bool] = defaultdict(bool)
    counter = 0

    for patient in patients:
        age = (config.reference_date - patient.date_of_birth).days // 365
        # Younger patients are less likely to have multiple chronic conditions
        if age < 16:
            num_conditions = 0 if rng.random() < 0.72 else 1
        else:
            roll = rng.random()
            if roll < 0.35:
                num_conditions = 0
            elif roll < 0.75:
                num_conditions = 1
            else:
                num_conditions = rng.choice([2, 3])

        if num_conditions == 0:
            continue

        chosen_conditions = rng.sample(MEDICAL_CONDITIONS_CATALOG, k=num_conditions)
        allergy_label, allergy_tag = rng.choice(KNOWN_ALLERGIES_POOL)
        if allergy_tag != "none":
            allergy_tags_by_patient[patient.id].add(allergy_tag)

        for cond in chosen_conditions:
            counter += 1
            status = rng.choice(cond["statuses"])
            severity = rng.choice(cond["severities"])
            if cond["condition_name"] == "Hypertension" and status in ("active", "under_monitoring"):
                hypertension_by_patient[patient.id] = True

            earliest_record = max(
                patient.date_of_birth + timedelta(days=365),
                patient.registration_date - timedelta(days=180),
            )
            latest_record = min(patient.registration_date, config.reference_date)
            if earliest_record > latest_record:
                recorded_date = latest_record
            else:
                span = (latest_record - earliest_record).days
                recorded_date = earliest_record + timedelta(days=rng.randint(0, span))

            med_text = (
                "None currently (resolved)"
                if status == "resolved"
                else rng.choice(cond["medications"])
            )

            history = PatientMedicalHistory(
                history_code=f"HIS-{counter:04d}",
                patient_id=patient.id,
                condition_name=cond["condition_name"],
                condition_status=status,
                severity=severity,
                current_medications=med_text,
                known_allergies=allergy_label,
                previous_diagnoses=cond["previous_diagnoses"],
                previous_consultations=cond["previous_consultations"],
                recorded_date=recorded_date,
                notes=(
                    f"{config.synthetic_note_prefix} Synthetic patient history for demo "
                    "workflows; not a clinically validated medical record."
                ),
                is_synthetic=True,
                data_source=config.demo_source_marker,
            )
            session.add(history)
            histories.append(history)

    session.flush()
    return histories, allergy_tags_by_patient, hypertension_by_patient


def generate_doctor_schedules(
    session: Session,
    doctors: list[Doctor],
    config: GeneratorConfig,
    scraped_schedule_by_doc_id: Optional[dict[int, dict[str, Any]]] = None,
) -> list[DoctorSchedule]:
    """Generate OPD schedules using scraped per-doctor slots/days where available."""
    schedules: list[DoctorSchedule] = []
    eff_from = config.reference_date - timedelta(days=config.historical_days)
    eff_to = config.reference_date + timedelta(days=config.future_days)
    weekdays_sun_to_fri = [6, 0, 1, 2, 3, 4]
    counter = 0

    for idx, doctor in enumerate(doctors):
        scraped_sched = (scraped_schedule_by_doc_id or {}).get(doctor.id) or {}
        scraped_days = scraped_sched.get("working_weekdays") or []
        scraped_windows = scraped_sched.get("session_windows") or []
        scraped_duration = scraped_sched.get("slot_duration_minutes") or config.slot_duration_minutes

        if scraped_days and scraped_windows:
            for dow in scraped_days:
                for win in scraped_windows:
                    s_parts = [int(x) for x in str(win["start"]).split(":")]
                    e_parts = [int(x) for x in str(win["end"]).split(":")]
                    start_t = time(s_parts[0], s_parts[1])
                    end_t = time(e_parts[0], e_parts[1])
                    counter += 1
                    sched = DoctorSchedule(
                        schedule_code=f"SCH-{counter:04d}",
                        doctor_id=doctor.id,
                        department_id=doctor.department_id,
                        day_of_week=dow,
                        day_name=_DAY_NAMES[dow],
                        session_type=str(win["session_type"])[:20],
                        opd_start_time=start_t,
                        opd_end_time=end_t,
                        slot_duration_minutes=int(scraped_duration),
                        is_working_day=True,
                        is_reduced_hours=(dow == 5),
                        effective_from=eff_from,
                        effective_to=eff_to,
                        data_source=config.demo_source_marker,
                    )
                    schedules.append(sched)
            continue

        # Fallback: rotating Sun-Fri schedule + reduced Saturday morning shift for ~1/3 doctors
        off_day = weekdays_sun_to_fri[idx % len(weekdays_sun_to_fri)]
        for dow in weekdays_sun_to_fri:
            if dow == off_day:
                continue
            for session_type, start_t, end_t in (
                ("morning", time(8, 30), time(13, 0)),
                ("afternoon", time(14, 0), time(18, 30)),
            ):
                counter += 1
                sched = DoctorSchedule(
                    schedule_code=f"SCH-{counter:04d}",
                    doctor_id=doctor.id,
                    department_id=doctor.department_id,
                    day_of_week=dow,
                    day_name=_DAY_NAMES[dow],
                    session_type=session_type,
                    opd_start_time=start_t,
                    opd_end_time=end_t,
                    slot_duration_minutes=config.slot_duration_minutes,
                    is_working_day=True,
                    is_reduced_hours=False,
                    effective_from=eff_from,
                    effective_to=eff_to,
                    data_source=config.demo_source_marker,
                )
                schedules.append(sched)

        if idx % 3 == 0:
            counter += 1
            sat_sched = DoctorSchedule(
                schedule_code=f"SCH-{counter:04d}",
                doctor_id=doctor.id,
                department_id=doctor.department_id,
                day_of_week=5,
                day_name=_DAY_NAMES[5],
                session_type="morning",
                opd_start_time=time(9, 0),
                opd_end_time=time(12, 0),
                slot_duration_minutes=config.slot_duration_minutes,
                is_working_day=True,
                is_reduced_hours=True,
                effective_from=eff_from,
                effective_to=eff_to,
                data_source=config.demo_source_marker,
            )
            schedules.append(sat_sched)

    session.add_all(schedules)
    session.flush()
    return schedules


def generate_appointment_slots(
    session: Session,
    rng: random.Random,
    schedules: list[DoctorSchedule],
    config: GeneratorConfig,
) -> list[AppointmentSlot]:
    """Expand weekly doctor schedules into concrete dated appointment slots."""
    sched_by_doc_dow: dict[tuple[int, int], list[DoctorSchedule]] = defaultdict(list)
    for sc in schedules:
        if sc.is_working_day:
            sched_by_doc_dow[(sc.doctor_id, sc.day_of_week)].append(sc)

    doctor_ids = sorted({sc.doctor_id for sc in schedules})
    start_date = config.reference_date - timedelta(days=config.historical_days)
    end_date = config.reference_date + timedelta(days=config.future_days)

    slots: list[AppointmentSlot] = []
    future_avail_count_by_doc: dict[int, int] = defaultdict(int)
    counter = 0

    total_days = (end_date - start_date).days + 1
    for offset in range(total_days):
        cur_date = start_date + timedelta(days=offset)
        dow = cur_date.weekday()
        for doc_id in doctor_ids:
            day_schedules = sched_by_doc_dow.get((doc_id, dow), [])
            for sc in day_schedules:
                windows = _generate_time_slots(
                    sc.opd_start_time, sc.opd_end_time, sc.slot_duration_minutes
                )
                for s_time, e_time in windows:
                    counter += 1
                    is_future = cur_date > config.reference_date
                    status = "available"
                    if rng.random() < 0.06:
                        if not is_future or future_avail_count_by_doc[doc_id] > 4:
                            status = "unavailable"
                    if is_future and status == "available":
                        future_avail_count_by_doc[doc_id] += 1

                    slot = AppointmentSlot(
                        slot_code=f"SLT-{counter:06d}",
                        schedule_id=sc.id,
                        doctor_id=sc.doctor_id,
                        department_id=sc.department_id,
                        slot_date=cur_date,
                        start_time=s_time,
                        end_time=e_time,
                        session_type=sc.session_type,
                        slot_duration_minutes=sc.slot_duration_minutes,
                        status=status,
                        data_source=config.demo_source_marker,
                    )
                    slots.append(slot)

    session.add_all(slots)
    session.flush()
    return slots


def _pick_patient_for_slot(
    rng: random.Random,
    slot: AppointmentSlot,
    dept_name: str,
    patients: list[Patient],
    pediatric_patients: list[Patient],
    female_patients: list[Patient],
) -> Optional[Patient]:
    """Select an eligible patient whose registration_date <= slot.slot_date."""
    lower_dept = dept_name.lower()
    if any(k in lower_dept for k in ("pediat", "paediat", "neonat")):
        pool = [p for p in pediatric_patients if p.registration_date <= slot.slot_date]
    elif any(k in lower_dept for k in ("gynec", "gynaec", "obstet", "breast")):
        pool = [p for p in female_patients if p.registration_date <= slot.slot_date]
    else:
        pool = []

    if not pool:
        pool = [p for p in patients if p.registration_date <= slot.slot_date]
    if not pool:
        return None
    return rng.choice(pool)


def _select_slots_balanced(
    rng: random.Random,
    pool: list[AppointmentSlot],
    target_count: int,
    reserve_future_per_doctor: int = 0,
) -> list[AppointmentSlot]:
    """Pick up to target_count slots with round-robin balance across doctors."""
    if target_count <= 0 or not pool:
        return []

    by_doc: dict[int, list[AppointmentSlot]] = defaultdict(list)
    for sl in pool:
        by_doc[sl.doctor_id].append(sl)

    for doc_slots in by_doc.values():
        rng.shuffle(doc_slots)
        if reserve_future_per_doctor > 0:
            keep = min(reserve_future_per_doctor, len(doc_slots))
            del doc_slots[:keep]

    selected: list[AppointmentSlot] = []
    doc_ids = sorted(by_doc.keys())
    rng.shuffle(doc_ids)

    while len(selected) < target_count:
        progressed = False
        for doc_id in doc_ids:
            if by_doc[doc_id] and len(selected) < target_count:
                selected.append(by_doc[doc_id].pop())
                progressed = True
        if not progressed:
            break
    return selected


def generate_appointments(
    session: Session,
    rng: random.Random,
    departments: list[Department],
    catalog_by_name: dict[str, dict[str, Any]],
    patients: list[Patient],
    slots: list[AppointmentSlot],
    config: GeneratorConfig,
) -> list[Appointment]:
    """Generate historical, today, and future appointments without slot conflicts."""
    dept_by_id = {d.id: d for d in departments}
    ref_date = config.reference_date

    pediatric_patients = [
        p for p in patients if (ref_date - p.date_of_birth).days // 365 <= 16
    ]
    female_patients = [
        p
        for p in patients
        if p.gender == "Female" and (ref_date - p.date_of_birth).days // 365 >= 16
    ]

    hist_pool = [s for s in slots if s.slot_date < ref_date and s.status == "available"]
    today_pool = [s for s in slots if s.slot_date == ref_date and s.status == "available"]
    future_pool = [s for s in slots if s.slot_date > ref_date and s.status == "available"]

    target_total = config.num_appointments
    target_today = min(len(today_pool), max(12, int(round(target_total * 0.06))))
    target_hist = min(len(hist_pool), int(round(target_total * 0.70)))
    target_future = min(len(future_pool), max(0, target_total - target_today - target_hist))

    picked_today = _select_slots_balanced(rng, today_pool, target_today)
    picked_hist = _select_slots_balanced(rng, hist_pool, target_hist)
    picked_future = _select_slots_balanced(
        rng, future_pool, target_future, reserve_future_per_doctor=3
    )

    chosen_slots = picked_hist + picked_today + picked_future
    shortfall = target_total - len(chosen_slots)
    if shortfall > 0:
        used_ids = {s.id for s in chosen_slots}
        extra_hist = [s for s in hist_pool if s.id not in used_ids]
        extra_picked = _select_slots_balanced(rng, extra_hist, shortfall)
        chosen_slots.extend(extra_picked)
        used_ids.update(s.id for s in extra_picked)
        shortfall = target_total - len(chosen_slots)
    if shortfall > 0:
        extra_future = [s for s in future_pool if s.id not in used_ids]
        extra_picked = _select_slots_balanced(
            rng, extra_future, shortfall, reserve_future_per_doctor=2
        )
        chosen_slots.extend(extra_picked)

    chosen_slots.sort(key=lambda s: (s.slot_date, s.start_time, s.doctor_id))

    appointments: list[Appointment] = []
    today_status_cycle = [
        "completed",
        "completed",
        "completed",
        "checked_in",
        "checked_in",
        "confirmed",
        "pending_confirmation",
        "cancelled",
        "no_show",
    ]
    today_idx = 0

    for idx, slot in enumerate(chosen_slots, start=1):
        dept = dept_by_id[slot.department_id]
        dept_spec = catalog_by_name[dept.name]
        patient = _pick_patient_for_slot(
            rng, slot, dept.name, patients, pediatric_patients, female_patients
        )
        if patient is None:
            continue

        appt_dt = datetime.combine(slot.slot_date, slot.start_time)

        if slot.slot_date < ref_date:
            booking_status = rng.choices(
                ["completed", "cancelled", "no_show"],
                weights=[0.76, 0.14, 0.10],
                k=1,
            )[0]
        elif slot.slot_date == ref_date:
            booking_status = today_status_cycle[today_idx % len(today_status_cycle)]
            today_idx += 1
        else:
            booking_status = rng.choices(
                ["confirmed", "pending_confirmation", "cancelled"],
                weights=[0.62, 0.24, 0.14],
                k=1,
            )[0]

        channel = _weighted_choice(rng, BOOKING_CHANNELS_WEIGHTED)
        if channel == "walk_in":
            booking_ts = appt_dt - timedelta(minutes=rng.randint(15, 75))
        else:
            lead_days = rng.randint(1, 14)
            lead_minutes = rng.randint(15, 360)
            booking_ts = appt_dt - timedelta(days=lead_days, minutes=lead_minutes)

        earliest_ts = datetime.combine(patient.registration_date, time(0, 0))
        if booking_ts < earliest_ts:
            booking_ts = appt_dt - timedelta(minutes=rng.randint(15, 90))
        if booking_ts > appt_dt:
            booking_ts = appt_dt - timedelta(minutes=15)

        if booking_status == "cancelled":
            confirmation_status = "cancelled"
            cancellation_reason = rng.choice(CANCELLATION_REASONS)
            slot.status = "available"
            check_in_time: Optional[datetime] = None
        else:
            confirmation_status = (
                "pending" if booking_status == "pending_confirmation" else "confirmed"
            )
            cancellation_reason = None
            slot.status = "booked"
            if booking_status in ("completed", "checked_in"):
                check_in_time = appt_dt + timedelta(minutes=rng.randint(-20, 10))
            else:
                check_in_time = None

        appt = Appointment(
            appointment_code=f"APT-{idx:05d}",
            patient_id=patient.id,
            doctor_id=slot.doctor_id,
            department_id=slot.department_id,
            slot_id=slot.id,
            appointment_date=slot.slot_date,
            appointment_time=slot.start_time,
            reason_for_visit=rng.choice(dept_spec["visit_reasons"]),
            booking_status=booking_status,
            booking_channel=channel,
            booking_timestamp=booking_ts,
            confirmation_status=confirmation_status,
            check_in_time=check_in_time,
            cancellation_reason=cancellation_reason,
            data_source=config.demo_source_marker,
        )
        session.add(appt)
        appointments.append(appt)

    session.flush()
    return appointments


def _infer_rx_route_and_timing(med_spec: dict[str, Any]) -> tuple[str, str]:
    """Derive medication route and timing string from seed medication metadata."""
    name_low = med_spec["name"].lower()
    instr_low = med_spec["instructions"].lower()
    freq_low = med_spec["frequency"].lower()

    if "inhaler" in name_low or "inhalation" in instr_low:
        route = "Inhaled"
    elif "drop" in name_low:
        route = "Drops"
    elif "cream" in name_low or "ointment" in name_low or "gel" in name_low or "apply" in instr_low:
        route = "Topical"
    elif "mouthwash" in name_low or "rinse" in instr_low:
        route = "Oral Rinse"
    elif "solution" in name_low or "syrup" in name_low:
        route = "Oral Liquid"
    else:
        route = "Oral"

    if "before breakfast" in instr_low or "before meals" in instr_low:
        timing = "Before meals"
    elif "after meals" in instr_low or "with breakfast" in instr_low or "after dinner" in instr_low or "after lunch" in instr_low:
        timing = "After meals"
    elif "bedtime" in instr_low or "nightly" in freq_low:
        timing = "At bedtime"
    else:
        timing = "As directed"
    return route, timing


def generate_opd_visits_and_clinical_records(
    session: Session,
    rng: random.Random,
    departments: list[Department],
    doctors: list[Doctor],
    patients: list[Patient],
    catalog_by_name: dict[str, dict[str, Any]],
    appointments: list[Appointment],
    allergy_tags_by_patient: dict[int, set[str]],
    hypertension_by_patient: dict[int, bool],
    config: GeneratorConfig,
) -> dict[str, Any]:
    """Generate completed and pending OPD visits, digital prescriptions, tests, and linked revenue."""
    dept_by_id = {d.id: d for d in departments}
    doc_by_id = {d.id: d for d in doctors}
    pat_by_id = {p.id: p for p in patients}

    active_appts = sorted(
        [
            a
            for a in appointments
            if a.booking_status in ("completed", "checked_in", "confirmed", "pending_confirmation")
        ],
        key=lambda a: (a.appointment_date, a.appointment_time, a.id),
    )

    visit_count_by_patient: dict[int, int] = defaultdict(int)
    counts: dict[str, Any] = {
        "opd_visits": 0,
        "opd_visits_completed": 0,
        "opd_visits_pending": 0,
        "diagnoses": 0,
        "prescriptions": 0,
        "lab_orders": 0,
    }

    for v_idx, appt in enumerate(active_appts, start=1):
        dept = dept_by_id[appt.department_id]
        doctor = doc_by_id[appt.doctor_id]
        patient = pat_by_id[appt.patient_id]
        dept_spec = catalog_by_name[dept.name]

        prior_visits = visit_count_by_patient[patient.id]
        visit_count_by_patient[patient.id] += 1
        if prior_visits == 0 and patient.registration_type == "new":
            visit_type = "new_consultation"
        elif prior_visits > 0:
            visit_type = rng.choices(["follow_up", "routine_checkup"], weights=[0.75, 0.25], k=1)[0]
        else:
            visit_type = rng.choices(
                ["new_consultation", "follow_up", "routine_checkup"],
                weights=[0.40, 0.40, 0.20],
                k=1,
            )[0]

        if appt.booking_status != "completed":
            pending_status = "checked_in" if appt.booking_status == "checked_in" else "pending"
            pending_visit = OpdVisit(
                visit_code=f"VIS-{v_idx:05d}",
                appointment_id=appt.id,
                patient_id=appt.patient_id,
                doctor_id=appt.doctor_id,
                department_id=appt.department_id,
                visit_date=appt.appointment_date,
                scheduled_time=appt.appointment_time,
                check_in_time=appt.check_in_time if pending_status == "checked_in" else None,
                consultation_start_time=None,
                consultation_end_time=None,
                waiting_time_minutes=None,
                appointment_delay_minutes=None,
                consultation_duration_minutes=None,
                visit_type=visit_type,
                consultation_fee_npr=doctor.consultation_fee_npr,
                currency=config.currency,
                visit_status=pending_status,
                chief_complaint=appt.reason_for_visit,
                recommended_tests_fee_npr=Decimal("0.00"),
                total_visit_revenue_npr=doctor.consultation_fee_npr,
                is_synthetic=True,
                data_source=config.demo_source_marker,
            )
            session.add(pending_visit)
            counts["opd_visits"] += 1
            counts["opd_visits_pending"] += 1
            continue

        scheduled_dt = datetime.combine(appt.appointment_date, appt.appointment_time)
        check_in_dt = appt.check_in_time or (scheduled_dt - timedelta(minutes=10))
        waiting_mins = rng.randint(5, 45)
        consult_start_dt = check_in_dt + timedelta(minutes=waiting_mins)
        delay_mins = max(0, int((consult_start_dt - scheduled_dt).total_seconds() // 60))
        duration_mins = rng.randint(12, 30)
        consult_end_dt = consult_start_dt + timedelta(minutes=duration_mins)

        # Synthetic vitals summary embedded directly in doctor's consultation form
        age = (appt.appointment_date - patient.date_of_birth).days // 365
        if hypertension_by_patient.get(patient.id):
            systolic = rng.randint(132, 154)
            diastolic = rng.randint(84, 96)
        elif age < 14:
            systolic = rng.randint(94, 114)
            diastolic = rng.randint(60, 74)
        else:
            systolic = rng.randint(108, 128)
            diastolic = rng.randint(68, 82)
        if systolic <= diastolic:
            systolic = diastolic + 30

        heart_rate = rng.randint(82, 108) if age < 14 else rng.randint(64, 94)
        temp_c = Decimal(f"{rng.uniform(36.4, 38.2):.1f}")
        spo2 = rng.randint(96, 99)
        vitals_str = (
            f"BP {systolic}/{diastolic} mmHg, HR {heart_rate} bpm, "
            f"Temp {temp_c}°C, SpO2 {spo2}% {config.synthetic_note_prefix}"
        )

        # Diagnoses (1 primary + optional secondary)
        diag_pool = dept_spec["diagnoses"]
        num_diags = 2 if (len(diag_pool) >= 2 and rng.random() < 0.25) else 1
        chosen_diags = rng.sample(diag_pool, k=num_diags)
        primary_dx_name = chosen_diags[0]["name"]
        follow_up = (
            appt.appointment_date + timedelta(days=rng.choice([14, 21, 30]))
            if rng.random() < 0.65
            else None
        )

        visit = OpdVisit(
            visit_code=f"VIS-{v_idx:05d}",
            appointment_id=appt.id,
            patient_id=appt.patient_id,
            doctor_id=appt.doctor_id,
            department_id=appt.department_id,
            visit_date=appt.appointment_date,
            scheduled_time=appt.appointment_time,
            check_in_time=check_in_dt,
            consultation_start_time=consult_start_dt,
            consultation_end_time=consult_end_dt,
            waiting_time_minutes=waiting_mins,
            appointment_delay_minutes=delay_mins,
            consultation_duration_minutes=duration_mins,
            visit_type=visit_type,
            consultation_fee_npr=doctor.consultation_fee_npr,
            currency=config.currency,
            visit_status="completed",
            chief_complaint=appt.reason_for_visit,
            clinical_notes=(
                f"{config.synthetic_note_prefix} Evaluated in {dept.name} for "
                f"{appt.reason_for_visit.lower()}. Clinical impression: {primary_dx_name}."
            ),
            examination_findings=(
                f"{config.synthetic_note_prefix} Alert and oriented; focused {dept.name} examination completed."
            ),
            vitals_summary=vitals_str,
            advice_and_precautions=(
                f"{config.synthetic_note_prefix} Maintain adequate hydration, follow prescribed medication schedule, "
                "and return earlier if symptoms worsen."
            ),
            follow_up_date=follow_up,
            recommended_tests_fee_npr=Decimal("0.00"),
            total_visit_revenue_npr=doctor.consultation_fee_npr,
            is_synthetic=True,
            data_source=config.demo_source_marker,
        )
        session.add(visit)
        session.flush()
        counts["opd_visits"] += 1
        counts["opd_visits_completed"] += 1

        for d_idx, diag_spec in enumerate(chosen_diags):
            counts["diagnoses"] += 1
            diagnosis = Diagnosis(
                diagnosis_code=f"DX-{counts['diagnoses']:05d}",
                visit_id=visit.id,
                patient_id=patient.id,
                doctor_id=doctor.id,
                icd10_code=diag_spec["icd10"],
                diagnosis_name=diag_spec["name"],
                diagnosis_type="primary" if d_idx == 0 else "secondary",
                severity=rng.choice(diag_spec["severities"]),
                notes=f"{config.synthetic_note_prefix} Synthetic demo diagnosis; not clinically validated.",
                diagnosed_at=consult_start_dt + timedelta(minutes=5),
                is_synthetic=True,
                data_source=config.demo_source_marker,
            )
            session.add(diagnosis)

        # Prescriptions (~85% of visits, filtered for patient allergies)
        patient_allergies = allergy_tags_by_patient.get(patient.id, set())
        safe_meds = [
            m
            for m in dept_spec["medications"]
            if m["allergy_tag"] == "none" or m["allergy_tag"] not in patient_allergies
        ]
        if safe_meds and rng.random() < 0.85:
            num_meds = rng.randint(1, min(2, len(safe_meds)))
            for med_spec in rng.sample(safe_meds, k=num_meds):
                counts["prescriptions"] += 1
                rx_route, rx_timing = _infer_rx_route_and_timing(med_spec)
                rx = Prescription(
                    prescription_code=f"RX-{counts['prescriptions']:05d}",
                    visit_id=visit.id,
                    patient_id=patient.id,
                    doctor_id=doctor.id,
                    medication_name=med_spec["name"],
                    dosage=med_spec["dosage"],
                    frequency=med_spec["frequency"],
                    route=rx_route,
                    timing=rx_timing,
                    duration_days=med_spec["duration_days"],
                    instructions=f"{med_spec['instructions']} {config.synthetic_note_prefix}",
                    prescribed_at=consult_end_dt - timedelta(minutes=2),
                    is_synthetic=True,
                    data_source=config.demo_source_marker,
                )
                session.add(rx)

        # Lab orders / recommended tests (~45% of visits) linked to OPD visit revenue
        lab_pool = dept_spec["lab_tests"]
        tests_fee_total = Decimal("0.00")
        if lab_pool and rng.random() < 0.45:
            num_labs = rng.randint(1, min(2, len(lab_pool)))
            for lab_spec in rng.sample(lab_pool, k=num_labs):
                counts["lab_orders"] += 1
                is_past = appt.appointment_date < config.reference_date
                order_status = (
                    "completed"
                    if is_past
                    else rng.choice(["ordered", "sample_collected", "in_progress"])
                )
                result_summary = None
                if order_status == "completed":
                    raw_res = (
                        lab_spec["normal_result"]
                        if rng.random() < 0.78
                        else lab_spec["abnormal_result"]
                    )
                    result_summary = f"{config.synthetic_note_prefix} {raw_res}"

                lab_seq = counts["lab_orders"]
                year = appt.appointment_date.year
                fee_dec = Decimal(f"{lab_spec['fee_npr']}.00")
                tests_fee_total += fee_dec
                lab = LabOrder(
                    lab_order_code=f"LAB-{lab_seq:05d}",
                    visit_id=visit.id,
                    patient_id=patient.id,
                    doctor_id=doctor.id,
                    test_name=lab_spec["name"],
                    test_category=lab_spec["category"],
                    priority=rng.choices(["routine", "urgent"], weights=[0.88, 0.12], k=1)[0],
                    order_status=order_status,
                    test_fee_npr=fee_dec,
                    currency=config.currency,
                    ordered_at=consult_end_dt - timedelta(minutes=3),
                    sample_id=f"SID-{year}-{lab_seq:05d}",
                    report_access_password=f"NMC-{rng.randint(100000, 999999)}",
                    bill_receipt_number=f"BILL-{year}-{lab_seq:05d}",
                    result_summary=result_summary,
                    is_synthetic=True,
                    data_source=config.demo_source_marker,
                )
                session.add(lab)

        visit.recommended_tests_fee_npr = tests_fee_total
        visit.total_visit_revenue_npr = visit.consultation_fee_npr + tests_fee_total

    # Ensure patients with >= 2 non-cancelled appointments are classified as returning
    for pat in patients:
        if visit_count_by_patient[pat.id] >= 2 and pat.registration_type != "returning":
            pat.registration_type = "returning"

    session.flush()
    return counts


def run_generation(
    config: GeneratorConfig,
    refresh: bool = False,
    doctors_limit: Optional[int] = None,
) -> dict[str, Any]:
    """Initialize schema, generate Hospital OPD data, and validate."""
    engine = get_hospital_engine(
        config.connection,
        database=config.database,
        allow_production_db=config.allow_production_db,
    )
    test_connection(engine)
    init_schema(engine)

    with session_scope(engine) as session:
        existing_counts = count_demo_records(session, config.demo_source_marker)
        existing_total = sum(existing_counts.values())

        if existing_total > 0 and not refresh:
            logger.warning(
                "Found %d existing demo records for data_source=%r. "
                "Skipping insertion to prevent duplicates (pass --refresh to regenerate).",
                existing_total,
                config.demo_source_marker,
            )
        else:
            if existing_total > 0 and refresh:
                logger.info("Refreshing existing demo dataset (--refresh)...")
                cleanup_demo_data(session, config.demo_source_marker, dry_run=False)
                session.flush()

            scraped_data = _load_scraped_data(config)
            rng = random.Random(config.random_seed)
            logger.info(
                "Generating Hospital OPD dataset (seed=%d, scraped=%s, marker=%r, ref_date=%s)...",
                config.random_seed,
                bool(scraped_data),
                config.demo_source_marker,
                config.reference_date.isoformat(),
            )
            departments, catalog_by_name = generate_departments(
                session, config, scraped_data=scraped_data
            )
            doctors, scraped_schedule_by_doc_id = generate_doctors(
                session,
                rng,
                departments,
                catalog_by_name,
                config,
                scraped_data=scraped_data,
                doctors_limit=doctors_limit,
            )
            packages = generate_health_packages(
                session, config, scraped_data=scraped_data
            )
            generate_symptom_mappings(
                session, departments, config, scraped_data=scraped_data
            )
            patients = generate_patients(session, rng, config)
            _, allergy_tags_by_patient, hypertension_by_patient = generate_medical_histories(
                session, rng, patients, config
            )
            schedules = generate_doctor_schedules(
                session,
                doctors,
                config,
                scraped_schedule_by_doc_id=scraped_schedule_by_doc_id,
            )
            slots = generate_appointment_slots(session, rng, schedules, config)
            appointments = generate_appointments(
                session,
                rng,
                departments,
                catalog_by_name,
                patients,
                slots,
                config,
            )
            clinical_counts = generate_opd_visits_and_clinical_records(
                session,
                rng,
                departments,
                doctors,
                patients,
                catalog_by_name,
                appointments,
                allergy_tags_by_patient,
                hypertension_by_patient,
                config,
            )
            users_count = generate_users(
                session,
                doctors,
                patients,
                appointments,
                config,
            )
            logger.info(
                "Inserted departments=%d, doctors=%d, health_packages=%d, patients=%d, "
                "schedules=%d, slots=%d, appointments=%d, visits=%d (completed=%d, pending=%d), "
                "diagnoses=%d, prescriptions=%d, lab_orders=%d, users=%d",
                len(departments),
                len(doctors),
                len(packages),
                len(patients),
                len(schedules),
                len(slots),
                len(appointments),
                clinical_counts["opd_visits"],
                clinical_counts["opd_visits_completed"],
                clinical_counts["opd_visits_pending"],
                clinical_counts["diagnoses"],
                clinical_counts["prescriptions"],
                clinical_counts["lab_orders"],
                users_count,
            )

        report = validate_demo_data(session, config)

    return {
        "validation_report": report,
    }


def generate_users(
    session: Session,
    doctors: list[Doctor],
    patients: list[Patient],
    appointments: list[Appointment],
    config: GeneratorConfig,
) -> int:
    """Seed stakeholder, doctor, and customer portal accounts."""
    marker = config.demo_source_marker
    rows: list[UserAccount] = []
    used_usernames: set[str] = set()
    used_emails: set[str] = set()
    user_idx = 0

    def _next_user(
        *,
        name: str,
        username: str,
        email: str,
        user_type: str,
        doctor_id: Optional[int] = None,
        patient_id: Optional[int] = None,
    ) -> None:
        nonlocal user_idx
        user_idx += 1
        uname = username.strip().lower()
        while uname in used_usernames:
            uname = f"{username.strip().lower()}_{user_idx}"
        used_usernames.add(uname)

        mail = email.strip().lower()
        while mail in used_emails:
            local, _, domain = mail.partition("@")
            mail = f"{local}.{user_idx}@{domain or 'nepalmediciti.demo.np'}"
        used_emails.add(mail)

        rows.append(
            UserAccount(
                user_code=f"USR-{user_idx:04d}",
                name=name,
                username=uname,
                email=mail,
                password_hash=hash_password(
                    "password123",
                    salt=f"nmc-{user_idx:04d}",
                    iterations=10_000,
                ),
                user_type=user_type,
                doctor_id=doctor_id,
                patient_id=patient_id,
                is_active=True,
                data_source=marker,
            )
        )

    # 1. Stakeholder accounts
    for name, uname, mail in (
        ("Suresh Rajbhandari", "stakeholder", "stakeholder@nepalmediciti.demo.np"),
        ("Dr. Anita Shrestha", "director", "director@nepalmediciti.demo.np"),
        ("Prakash Adhikari", "operations", "operations@nepalmediciti.demo.np"),
    ):
        _next_user(name=name, username=uname, email=mail, user_type="stakeholder")

    # 2. Doctor accounts (pick busiest doctor with completed & pending visits as primary demo doctor)
    doc_completed_cnt: dict[int, int] = defaultdict(int)
    doc_pending_cnt: dict[int, int] = defaultdict(int)
    pat_appt_cnt: dict[int, int] = defaultdict(int)
    for ap in appointments:
        if ap.booking_status == "completed":
            doc_completed_cnt[ap.doctor_id] += 1
        elif ap.booking_status in ("scheduled", "confirmed"):
            doc_pending_cnt[ap.doctor_id] += 1
        if ap.booking_status != "cancelled":
            pat_appt_cnt[ap.patient_id] += 1

    active_doctors = [d for d in doctors if d.is_active]
    primary_doc: Optional[Doctor] = None
    if active_doctors:
        primary_doc = max(
            active_doctors,
            key=lambda d: (
                min(doc_completed_cnt[d.id], 1) + min(doc_pending_cnt[d.id], 1),
                doc_completed_cnt[d.id] + doc_pending_cnt[d.id],
                -d.id,
            ),
        )
    for doc in active_doctors:
        code_slug = doc.doctor_code.lower().replace("-", "")
        if primary_doc is not None and doc.id == primary_doc.id:
            uname = "doctor"
            mail = "doctor@nepalmediciti.demo.np"
        else:
            uname = f"dr.{code_slug}"
            mail = f"dr.{code_slug}@nepalmediciti.demo.np"
        _next_user(
            name=doc.full_name,
            username=uname,
            email=mail,
            user_type="doctor",
            doctor_id=doc.id,
        )

    # 3. Customer (patient) accounts
    primary_pat: Optional[Patient] = None
    if patients:
        primary_pat = max(patients, key=lambda p: (pat_appt_cnt[p.id], -p.id))
    for pat in patients:
        code_slug = pat.patient_code.lower().replace("-", "")
        if primary_pat is not None and pat.id == primary_pat.id:
            uname = "patient"
            mail = "patient@nepalmediciti.demo.np"
        else:
            uname = f"pat.{code_slug}"
            raw_mail = (pat.email or "").strip().lower()
            mail = raw_mail if raw_mail and "@" in raw_mail else f"pat.{code_slug}@patient.demo.np"
        _next_user(
            name=pat.full_name,
            username=uname,
            email=mail,
            user_type="customer",
            patient_id=pat.id,
        )

    session.add_all(rows)
    session.flush()
    return len(rows)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate reproducible synthetic Hospital OPD data for Agentic AI demos."
    )
    parser.add_argument(
        "--connection",
        help="Laravel-style DB connection (pgsql, mysql, sqlite, sqlsrv).",
    )
    parser.add_argument(
        "--database",
        help="Override target database name (or SQLite file path) for the hospital domain.",
    )
    parser.add_argument("--seed", type=int, help="Random seed (default: 42).")
    parser.add_argument("--patients", type=int, help="Number of fictional patients (default: 180).")
    parser.add_argument("--doctors", type=int, help="Limit/set number of doctors.")
    parser.add_argument(
        "--no-scraped",
        action="store_true",
        help="Ignore scraped Nepal Mediciti JSON and use synthetic fallback catalogs only.",
    )
    parser.add_argument(
        "--appointments", type=int, help="Target number of appointments (default: 800)."
    )
    parser.add_argument(
        "--historical-days", type=int, help="Days of historical schedules/data (default: 30)."
    )
    parser.add_argument(
        "--future-days", type=int, help="Days of future slot availability (default: 14)."
    )
    parser.add_argument(
        "--slot-duration",
        type=int,
        choices=[10, 15, 20, 30, 45, 60],
        help="Consultation slot duration in minutes (default: 30).",
    )
    parser.add_argument(
        "--reference-date",
        help="Reference 'today' date in YYYY-MM-DD format (default: today).",
    )
    parser.add_argument(
        "--cleanup",
        action="store_true",
        help="Delete only generated demo records and exit.",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Clear existing demo records first, then regenerate fresh data.",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Run post-insert validation checks and agent smoke queries without inserting.",
    )
    parser.add_argument(
        "--sync-symptoms",
        action="store_true",
        help="Insert any missing curated symptom-to-department mappings into the existing database.",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Skip interactive confirmation prompt for --cleanup.",
    )
    parser.add_argument(
        "--allow-prod-name",
        action="store_true",
        help="Allow running even if database name contains 'prod' or 'production'.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable debug logging and print AI agent query samples as JSON.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    ref_date = date.fromisoformat(args.reference_date) if args.reference_date else None
    config = GeneratorConfig.from_env(
        connection=args.connection,
        database=args.database,
        random_seed=args.seed,
        num_patients=args.patients,
        num_doctors=args.doctors,
        num_appointments=args.appointments,
        historical_days=args.historical_days,
        future_days=args.future_days,
        slot_duration_minutes=args.slot_duration,
        reference_date=ref_date,
        use_scraped_data=False if args.no_scraped else None,
        allow_production_db=args.allow_prod_name or None,
    )

    try:
        if args.cleanup:
            engine = get_hospital_engine(
                config.connection,
                database=config.database,
                allow_production_db=config.allow_production_db,
            )
            test_connection(engine)
            init_schema(engine)
            with session_scope(engine) as session:
                counts = count_demo_records(session, config.demo_source_marker)
                total = sum(counts.values())
                if total == 0:
                    print("No demo records found to clean up.")
                    return 0
                if not args.yes:
                    reply = input(
                        f"Delete {total} demo records tagged {config.demo_source_marker!r}? [y/N]: "
                    ).strip()
                    if reply.lower() not in ("y", "yes"):
                        print("Cleanup aborted.")
                        return 1
                deleted = cleanup_demo_data(session, config.demo_source_marker, dry_run=False)
                print(f"Deleted {sum(deleted.values())} demo records.")
            return 0

        if args.sync_symptoms:
            engine = get_hospital_engine(
                config.connection,
                database=config.database,
                allow_production_db=config.allow_production_db,
            )
            test_connection(engine)
            with session_scope(engine) as session:
                inserted, updated = sync_symptom_mappings(session, config)
                logger.info(
                    "Synced %d new and updated %d existing symptom-to-department mapping(s).",
                    inserted,
                    updated,
                )
                report = validate_demo_data(session, config)
                print_validation_report(report)
                if args.verbose:
                    print("\n=== Agent Smoke Query Samples ===")
                    print(json.dumps(report.agent_query_samples, indent=2))
                return 0 if report.passed else 1

        if args.validate_only:
            engine = get_hospital_engine(
                config.connection,
                database=config.database,
                allow_production_db=config.allow_production_db,
            )
            test_connection(engine)
            with session_scope(engine) as session:
                report = validate_demo_data(session, config)
                print_validation_report(report)
                if args.verbose:
                    print("\n=== Agent Smoke Query Samples ===")
                    print(json.dumps(report.agent_query_samples, indent=2))
                return 0 if report.passed else 1

        result = run_generation(config, refresh=args.refresh, doctors_limit=args.doctors)
        report = result["validation_report"]
        print_validation_report(report)
        if args.verbose:
            print("\n=== Agent Smoke Query Samples ===")
            print(json.dumps(report.agent_query_samples, indent=2))
        return 0 if report.passed else 1

    except Exception as exc:
        logger.error("Execution failed: %s", exc, exc_info=args.verbose)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
