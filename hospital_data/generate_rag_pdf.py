"""Generate a RAG-optimized, plain-language Q&A Knowledge Base PDF from Nepal Mediciti data."""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
)

logger = logging.getLogger(__name__)

DEFAULT_INPUT_JSON = (
    Path(__file__).resolve().parent / "scraped_data" / "nepal_mediciti_data.json"
)
DEFAULT_OUTPUT_PDF = (
    Path(__file__).resolve().parent / "output" / "nepal_mediciti_rag_qa.pdf"
)

PRIMARY_PURPLE = colors.HexColor("#5B2173")
ACCENT_TEAL = colors.HexColor("#0F6E7A")
LIGHT_BG = colors.HexColor("#F5F0F8")
SOFT_TEAL_BG = colors.HexColor("#EEF7F8")
BORDER_GRAY = colors.HexColor("#D6D3DC")
TEXT_DARK = colors.HexColor("#1F242D")
TEXT_MUTED = colors.HexColor("#4B5563")

_NOISE_PHRASES = (
    "something went wrong",
    "please refresh the page",
    "please refresh",
    "please reload",
    "reload the page",
    "reload this page",
    "try again later",
    "failed to load",
    "error loading",
    "unable to load",
    "chunkloaderror",
    "tap each pillar to explore",
    "leave your details and we'll reach out",
    "leave your details and we’ll reach out",
    "fill in the form and our team will get back to you",
    "we're here to help — reach us any time",
    "we’re here to help — reach us any time",
    "click any document to open it",
)

_TYPO_REPLACEMENTS = (
    ("Beast Radiation", "Breast Radiation"),
    ("Fluroscopic", "Fluoroscopic"),
    ("Fluroscence", "Fluorescence"),
    ("Pharmocotherapy", "Pharmacotherapy"),
    ("Ampulllary", "Ampullary"),
    ("injected om masseter", "injected on masseter"),
)

_DEGREE_TOKENS = {
    "M.B.B.S.", "M.B.B.S", "MBBS", "M.D.", "M.D", "MD", "M.S.", "M.S", "MS",
    "M.CH", "M.CH.", "MCH", "D.M.", "DM", "B.D.S.", "BDS", "M.D.S.", "MDS",
    "BPT", "MPT", "B.P.T.", "M.P.T.", "PH.D.", "PHD", "FCPS", "FRCS", "MRCP",
    "DNB", "MNAMS", "MPH", "DGO", "DCH", "DLO", "DOMS", "DA", "DTCD", "MD/MS",
    "B.SC", "M.SC", "B.N.", "M.N.",
}

# Plain-English display names and everyday patient search keywords for all 37 departments.
DEPARTMENT_PLAIN_NAMES: dict[str, tuple[str, list[str]]] = {
    "Anesthesia and Pain Management": (
        "Pain Relief & Anesthesia Care",
        ["pain clinic", "nerve pain", "back pain injection", "anesthesia", "surgery pain relief"],
    ),
    "Medical Oncology": (
        "Cancer Medicine & Chemotherapy",
        ["cancer doctor", "chemotherapy", "immunotherapy", "tumor treatment", "oncologist"],
    ),
    "Cardiology": (
        "Heart & Blood Pressure Care",
        ["heart doctor", "chest pain", "ECG", "echo", "BP", "blood pressure", "heart attack", "cardiologist"],
    ),
    "Cardio Vascular and Thoracic Surgery": (
        "Heart, Chest & Blood Vessel Surgery",
        ["heart surgery", "bypass surgery", "CABG", "valve surgery", "lung surgery", "vascular surgeon"],
    ),
    "Clinical Hematology": (
        "Blood & Bone Marrow Disorders",
        ["blood disease", "low hemoglobin", "anemia", "leukemia", "platelet problem", "bone marrow"],
    ),
    "Dietetics and Nutrition": (
        "Diet, Weight & Nutrition Advice",
        ["dietitian", "nutritionist", "weight loss diet", "diabetes diet", "meal plan"],
    ),
    "Colorectal Surgery": (
        "Colon, Rectum & Piles Surgery",
        ["piles", "hemorrhoids", "fissure", "fistula", "colon surgery", "rectal bleeding"],
    ),
    "Comprehensive Breast Care Center": (
        "Breast Health & Breast Cancer Care",
        ["breast lump", "mammogram", "breast pain", "breast cancer", "breast clinic"],
    ),
    "Critical Care Medicine": (
        "Intensive Care (ICU) Medicine",
        ["ICU", "critical care", "ventilator", "ECMO", "life support", "serious illness"],
    ),
    "Dentistry": (
        "Dental, Teeth & Gum Care",
        ["dentist", "toothache", "root canal", "braces", "dental implant", "gum bleeding", "scaling"],
    ),
    "Dermato-Venereology & Cosmetology": (
        "Skin, Hair, Nail & Cosmetic Care",
        ["skin doctor", "dermatologist", "acne", "pimples", "rash", "itching", "hair fall", "eczema", "allergy"],
    ),
    "ENT-Head and Neck Surgery": (
        "Ear, Nose, Throat (ENT) & Neck Care",
        ["ENT doctor", "ear pain", "sinus", "tonsils", "hearing loss", "sore throat", "snoring", "voice change"],
    ),
    "Emergency Medicine And Pre-Hospital Care": (
        "24/7 Emergency, Trauma & Ambulance Care",
        ["emergency", "accident", "trauma", "ambulance", "heli rescue", "1134", "urgent care"],
    ),
    "Gastroenterology, Hepatology and Endoscopy": (
        "Stomach, Liver & Endoscopy Care",
        ["gastric", "acidity", "stomach pain", "liver problem", "jaundice", "endoscopy", "colonoscopy", "ulcer"],
    ),
    "General and Digestive Diseases, Unit 1": (
        "General & Stomach Surgery (Unit 1)",
        ["general surgeon", "appendix", "gallbladder stone", "hernia", "laparoscopic surgery"],
    ),
    "General And Digestive Diseases, Unit 2": (
        "General & Stomach Surgery (Unit 2)",
        ["general surgeon", "laparoscopic surgery", "hernia", "digestive surgery", "gallstones"],
    ),
    "Hepato-Pancreato-Biliary and Liver Transplant Unit": (
        "Liver, Gallbladder & Pancreas Surgery",
        ["liver transplant", "liver surgeon", "pancreas", "bile duct", "gallbladder surgery"],
    ),
    "Internal Medicine and Endocrinology": (
        "General Medicine, Diabetes & Thyroid Care",
        ["general physician", "fever", "diabetes", "sugar", "thyroid", "hormone", "high BP", "fatigue"],
    ),
    "Laboratory Medicine and Pathology": (
        "Blood Tests, Biopsy & Diagnostic Lab",
        ["blood test", "lab report", "urine test", "pathology", "biopsy", "Category A lab"],
    ),
    "Neonatology": (
        "Newborn & NICU Baby Care",
        ["newborn doctor", "premature baby", "NICU", "baby jaundice", "infant intensive care"],
    ),
    "Nephrology & Kidney Transplantation": (
        "Kidney Care, Dialysis & Kidney Transplant",
        ["kidney doctor", "nephrologist", "dialysis", "creatinine high", "kidney failure", "kidney transplant"],
    ),
    "Neurology": (
        "Brain, Nerve, Stroke & Headache Care",
        ["neurologist", "migraine", "headache", "stroke", "paralysis", "seizure", "epilepsy", "nerve numbness"],
    ),
    "Neurosurgery": (
        "Brain & Spine Surgery",
        ["neurosurgeon", "brain tumor", "head injury", "slip disc", "spine surgery", "brain surgery"],
    ),
    "Obstetrics and Gynaecology": (
        "Women's Health, Pregnancy & Maternity",
        ["gynecologist", "pregnancy", "delivery", "maternity", "periods problem", "PCOS", "women doctor"],
    ),
    "Ophthalmology": (
        "Eye Care & Vision Surgery",
        ["eye doctor", "ophthalmologist", "cataract", "blurry vision", "eye checkup", "glasses"],
    ),
    "Orthopaedic Surgery": (
        "Bone, Joint, Fracture & Spine Care",
        ["orthopedic", "bone doctor", "fracture", "knee pain", "joint replacement", "back pain", "sports injury"],
    ),
    "Paediatrics": (
        "Children & Baby Health (Pediatrics)",
        ["child specialist", "pediatrician", "baby fever", "vaccination", "child cough", "kids doctor"],
    ),
    "Physiotherapy and Rehabilitation": (
        "Physiotherapy, Rehab & Recovery",
        ["physiotherapy", "physio", "rehab", "stroke recovery", "back exercise", "sports rehab", "chiropractic"],
    ),
    "Plastic Surgery and Reconstruction": (
        "Plastic, Burn & Reconstructive Surgery",
        ["plastic surgeon", "burn treatment", "scar repair", "cosmetic surgery", "reconstructive surgery"],
    ),
    "Psychiatry and Clinical Psychology": (
        "Mental Health, Counseling & Psychiatry",
        ["psychiatrist", "psychologist", "depression", "anxiety", "stress", "sleep problem", "counseling"],
    ),
    "Pulmonary, Critical Care & Sleep Medicine": (
        "Lung, Breathing, Asthma & Sleep Care",
        ["chest doctor", "pulmonologist", "asthma", "cough", "breathing problem", "COPD", "sleep apnea", "snoring"],
    ),
    "Quality, Patient Safety and Infection Control": (
        "Hospital Quality & Patient Safety Unit",
        ["NABH quality", "patient safety", "infection control", "hospital standards"],
    ),
    "Radiology and Imaging": (
        "X-Ray, Ultrasound, CT Scan & 3T MRI",
        ["MRI", "CT scan", "ultrasound", "USG", "X-ray", "mammography", "scan center"],
    ),
    "Research and Academic unit": (
        "Medical Education & Clinical Research",
        ["medical research", "academic training", "clinical trials"],
    ),
    "Rheumatology": (
        "Arthritis, Joint Swelling & Autoimmune Care",
        ["rheumatologist", "arthritis", "joint swelling", "lupus", "gout", "uric acid", "autoimmune"],
    ),
    "Urology and Kidney Transplantation": (
        "Urine, Prostate, Kidney Stone & Urology Surgery",
        ["urologist", "kidney stone", "urine infection", "prostate", "blood in urine", "kidney transplant surgery"],
    ),
    "Wellness": (
        "Preventive Health Checkups & Wellness",
        ["full body checkup", "health package", "preventive screening", "executive checkup"],
    ),
}

# Maps irregular scraped doctor department labels to official department names.
_DOCTOR_DEPT_ALIASES: dict[str, str] = {
    "cardiovascular and thoracic surgery": "Cardio Vascular and Thoracic Surgery",
    "paediatric cardiology": "Cardiology",
    "paediatric cataract surgery": "Ophthalmology",
    "ent head and neck surgeon": "ENT-Head and Neck Surgery",
    "speech and swallowing therapy": "ENT-Head and Neck Surgery",
    "prosthodontist": "Dentistry",
    "cardiopulmonary rehabilitation": "Physiotherapy and Rehabilitation",
    "physiotherapy in musculoskeletal disorders and sports": "Physiotherapy and Rehabilitation",
    "neurology & psychosomatic disorders": "Neurology",
}


@dataclass
class RagChunk:
    """Self-contained knowledge unit designed for dense + keyword RAG retrieval."""

    chunk_id: str
    section_id: str
    section_title: str
    category: str
    topic: str
    question: str
    aliases: list[str]
    answer: str
    key_facts: list[str] = field(default_factory=list)
    source_url: str = ""
    live_data_note: str = ""


def _esc(text: Any) -> str:
    """Escape text for ReportLab Paragraph XML markup."""
    return escape(str(text or "").strip())


def _sanitize_text(text: Any) -> str:
    """Clean whitespace, fix typos, and strip any SPA error or UI CTA boilerplate."""
    raw = str(text or "")
    for old, new in _TYPO_REPLACEMENTS:
        raw = raw.replace(old, new)
    cleaned = re.sub(r"\s+", " ", raw).strip()
    cleaned = re.sub(r"\.([A-Z])", r". \1", cleaned)
    # Remove any accidentally embedded SPA error or CTA sentences
    for phrase in _NOISE_PHRASES:
        cleaned = re.sub(re.escape(phrase) + r"[.!]?", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _clean_sentence_end(text: str) -> str:
    cleaned = _sanitize_text(text)
    if cleaned and cleaned[-1] not in ".!?":
        cleaned += "."
    return cleaned


def _format_qualifications(quals: list[str]) -> str:
    """Group raw degree/year/institution arrays into readable qualification entries."""
    items = [_sanitize_text(q) for q in quals if _sanitize_text(q)]
    if not items:
        return "Medical Specialist"

    grouped: list[str] = []
    cur_degree = ""
    cur_meta: list[str] = []

    def _is_degree(token: str) -> bool:
        up = token.upper().strip(",.")
        first_word = token.split()[0].upper().strip(",.")
        return (
            up in _DEGREE_TOKENS
            or first_word in _DEGREE_TOKENS
            or "fellowship" in token.lower()
            or "diploma" in token.lower()
            or "board" in token.lower()
        )

    for item in items:
        if _is_degree(item):
            if cur_degree:
                entry = f"{cur_degree} ({', '.join(cur_meta)})" if cur_meta else cur_degree
                grouped.append(entry)
            cur_degree = item
            cur_meta = []
        elif cur_degree:
            cur_meta.append(item)
        else:
            grouped.append(item)

    if cur_degree:
        entry = f"{cur_degree} ({', '.join(cur_meta)})" if cur_meta else cur_degree
        grouped.append(entry)
    return "; ".join(grouped)


def _format_languages(langs: list[str]) -> str:
    cleaned = []
    for lg in langs:
        s = _sanitize_text(lg)
        if s:
            cleaned.append(s.title() if s.isupper() else s)
    return ", ".join(cleaned)


def _normalize_doctor_department(raw_dept: str, official_names: set[str]) -> str:
    dept = _sanitize_text(raw_dept)
    if dept in official_names:
        return dept
    low = dept.lower()
    if low in _DOCTOR_DEPT_ALIASES:
        return _DOCTOR_DEPT_ALIASES[low]
    if "orthodont" in low or "periodont" in low or "dental" in low or "aligner" in low:
        return "Dentistry"
    if "rehabilitation" in low or "physiotherapy" in low:
        return "Physiotherapy and Rehabilitation"
    if "ent" in low or "speech" in low:
        return "ENT-Head and Neck Surgery"
    if "cardiac" in low or "cardio" in low:
        return "Cardiology"
    return dept or "General Medicine"


def _find_info_page(info_pages: list[dict[str, Any]], fragment: str) -> dict[str, Any] | None:
    for page in info_pages:
        url = page.get("url", "")
        if fragment == "/" and url.rstrip("/") == "https://www.nepalmediciti.com":
            return page
        if fragment != "/" and fragment in url:
            return page
    return None


def _clean_paragraphs(page: dict[str, Any] | None, skip_short: int = 20) -> list[str]:
    if not page:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for p in page.get("paragraphs", []):
        cleaned = _sanitize_text(p)
        if len(cleaned) < skip_short:
            continue
        low = cleaned.lower()
        if low not in seen:
            seen.add(low)
            out.append(cleaned)
    return out


def _group_symptoms_by_system(symptoms: list[dict[str, str]]) -> list[tuple[str, str, str, list[str], list[str]]]:
    """Group all scraped symptom entries into 12 everyday body-system categories."""
    buckets: list[tuple[str, str, str, tuple[str, ...], list[str]]] = [
        (
            "Heart, Chest Pain & Blood Pressure Problems",
            "Cardiology & Cardio Vascular Surgery",
            "heart symptoms, chest pain, high BP, palpitations, cholesterol, shortness of breath",
            (
                "heart", "cardiac", "angina", "chest pain", "chest tightness", "palpitation",
                "arrhythmia", "hypertension", "blood pressure", "aortic", "coronary", "valve",
                "cholesterol", "lipid", "atrial", "bradycardia", "tachycardia", "myocardial",
                "pericard", "endocard", "aneurysm", "vascular", "varicose", "dvt", "thromb",
                "edema", "swelling of legs", "fainting", "syncope",
            ),
            [],
        ),
        (
            "Brain, Headache, Stroke & Nerve Problems",
            "Neurology & Neurosurgery",
            "headache, migraine, dizziness, stroke, seizures, fits, numbness, memory loss",
            (
                "headache", "migraine", "stroke", "seizure", "epilep", "fits", "convulsion",
                "dizz", "vertigo", "tremor", "parkinson", "alzheimer", "dementia", "memory",
                "neuro", "nerve", "numbness", "tingling", "paralysis", "weakness", "brain",
                "mening", "concussion", "head injury", "coma", "ataxia", "sciatica",
                "neuralgia", "bell s palsy", "bells palsy", "multiple sclerosis", "myasthenia",
                "hydrocephalus", "aneurysm", "sleep", "night terror", "nightmare", "insomnia",
            ),
            [],
        ),
        (
            "Stomach, Liver, Gas, Acidity & Digestion Problems",
            "Gastroenterology, Hepatology, General Surgery & Colorectal Surgery",
            "stomach pain, gas, acidity, jaundice, liver, piles, constipation, vomiting, diarrhea",
            (
                "abdom", "stomach", "gastr", "acid", "gerd", "heartburn", "reflux", "ulcer",
                "liver", "hepat", "jaundice", "cirrhosis", "fatty liver", "gall", "biliary",
                "pancrea", "colon", "rectal", "anal", "piles", "hemorrhoid", "fissure", "fistula",
                "constipat", "diarrh", "diarrhea", "vomit", "nausea", "bloating", "indigestion",
                "bowel", "ibs", "crohn", "colitis", "celiac", "gi ", "esophag", "oesophag",
                "hernia", "appendic", "ascites", "achalasia", "dysphagia", "swallowing",
                "stool", "melena", "bleeding per rectum",
            ),
            [],
        ),
        (
            "Breathing, Lung, Cough & Sleep Apnea Problems",
            "Pulmonary, Critical Care & Sleep Medicine",
            "cough, asthma, breathing difficulty, wheezing, TB, pneumonia, snoring",
            (
                "lung", "pulmonary", "respiratory", "breath", "asthma", "copd", "bronch",
                "cough", "pneumonia", "tuberculosis", "tb", "pleural", "pneumothorax",
                "sleep apnea", "snoring", "wheez", "hemoptysis", "sputum", "hypoxia",
                "interstitial", "emphysema", "sinusitis",
            ),
            [],
        ),
        (
            "Bone, Joint, Back Pain, Arthritis & Injury Problems",
            "Orthopaedic Surgery, Rheumatology & Physiotherapy",
            "back pain, knee pain, joint swelling, fracture, arthritis, uric acid, muscle pain",
            (
                "bone", "joint", "arthritis", "osteo", "rheumat", "gout", "uric acid",
                "back pain", "neck pain", "knee", "shoulder", "ankle", "hip", "elbow", "wrist",
                "spine", "spinal", "disc", "scoliosis", "spondyl", "fracture", "sprain",
                "strain", "ligament", "meniscus", "acl", "pcl", "tendon", "muscle", "myalgia",
                "fibromyalgia", "lupus", "carpal tunnel", "bursitis", "plantar", "foot pain",
                "heel pain", "osteoporosis", "orthop", "dislocation", "swollen joint",
            ),
            [],
        ),
        (
            "Kidney, Urine, Bladder & Prostate Problems",
            "Nephrology & Urology",
            "kidney stone, urine burning, UTI, prostate, swelling, dialysis, creatinine",
            (
                "kidney", "renal", "nephr", "urine", "urinary", "uti", "bladder", "prostate",
                "bph", "urol", "stone", "calculi", "hematuria", "incontinence", "retention",
                "ureter", "urethra", "dialysis", "erectile", "testicular", "scrot", "hydrocele",
                "varicocele", "phimosis", "proteinuria",
            ),
            [],
        ),
        (
            "Women's Health, Pregnancy & Breast Problems",
            "Obstetrics and Gynaecology & Comprehensive Breast Care Center",
            "pregnancy, irregular periods, PCOS, fibroids, menopause, breast lump, vaginal discharge",
            (
                "pregnan", "gynae", "gyne", "obstet", "period", "menstru", "dysmenorrhea",
                "amenorrhea", "menorrhagia", "pcos", "pcod", "ovary", "ovarian", "uterus",
                "uterine", "fibroid", "endometri", "cervi", "vaginal", "pelvic", "menopause",
                "infertility", "miscarriage", "ectopic", "breast", "mastitis", "lactation",
                "postpartum", "labor", "labour",
            ),
            [],
        ),
        (
            "Children's & Newborn Health Problems",
            "Paediatrics & Neonatology",
            "baby fever, newborn jaundice, child cough, vaccination, child growth, earache in kids",
            (
                "child", "paediatric", "pediatric", "newborn", "neonat", "infant", "baby",
                "congenital", "autism", "adhd", "croup", "measles", "mumps", "chickenpox",
                "rickets", "growth delay", "developmental", "febrile", "colic",
            ),
            [],
        ),
        (
            "Ear, Nose, Throat (ENT), Eye & Dental Problems",
            "ENT-Head and Neck Surgery, Ophthalmology & Dentistry",
            "ear pain, sore throat, sinus, hearing loss, blurry vision, cataract, toothache",
            (
                "ear", "hearing", "tinnitus", "otitis", "mastoid", "nose", "nasal", "sinus",
                "epistaxis", "nosebleed", "throat", "tonsil", "adenoid", "voice", "hoarse",
                "larynx", "pharynx", "mouth", "oral", "tongue", "salivary", "thyroid nodule",
                "neck mass", "eye", "vision", "cataract", "glaucoma", "conjunctiv", "retina",
                "cornea", "squint", "blur", "blind", "tooth", "teeth", "dental", "gum", "jaw",
                "tmj", "cleft",
            ),
            [],
        ),
        (
            "Skin, Hair, Allergy & Nail Problems",
            "Dermato-Venereology & Cosmetology",
            "skin rash, acne, pimples, itching, allergy, hair fall, dandruff, fungal infection",
            (
                "skin", "acne", "pimple", "rash", "itch", "eczema", "psoriasis", "urticaria",
                "hives", "allergy", "allergic", "alopecia", "hair", "dandruff", "fungal",
                "ringworm", "scabies", "vitiligo", "pigmentation", "melasma", "wart", "mole",
                "abscess", "boil", "cellulitis", "herpes", "shingles", "nail", "dermat",
                "keloid", "scar", "burn", "ulceration",
            ),
            [],
        ),
        (
            "Diabetes, Thyroid, Fever, Blood & Cancer Conditions",
            "Internal Medicine, Endocrinology, Hematology & Medical Oncology",
            "diabetes, high blood sugar, thyroid, fever, anemia, fatigue, cancer, tumor, weight loss",
            (
                "diabet", "sugar", "glucose", "thyroid", "hypothyroid", "hyperthyroid",
                "hormone", "endocrin", "pituitary", "adrenal", "obesity", "metabolic",
                "fever", "infection", "typhoid", "dengue", "malaria", "sepsis", "fatigue",
                "tired", "anemia", "anaemia", "bleeding", "clotting", "platelet", "leukemia",
                "lymphoma", "myeloma", "cancer", "tumor", "tumour", "carcinoma", "sarcoma",
                "oncology", "weight loss", "vitamin", "dehydration", "electrolyte", "autoimmune",
            ),
            [],
        ),
        (
            "Mental Health, Stress, Anxiety & General Symptoms",
            "Psychiatry, Clinical Psychology & General Medicine",
            "anxiety, depression, stress, panic attack, mood swings, memory, general checkup",
            (),
            [],
        ),
    ]

    for sym in symptoms:
        name = _sanitize_text(sym.get("name", ""))
        if not name:
            continue
        low = name.lower()
        placed = False
        for _, _, _, keywords, items in buckets[:-1]:
            if any(kw in low for kw in keywords):
                items.append(name)
                placed = True
                break
        if not placed:
            buckets[-1][4].append(name)

    return [
        (title, depts, aliases, items)
        for title, depts, aliases, _, items in buckets
        if items
    ]


def build_rag_chunks(data: dict[str, Any]) -> tuple[dict[str, Any], list[RagChunk]]:
    """Transform scraped hospital JSON into structured, plain-language RAG chunks."""
    info = data.get("hospital_info", {})
    departments: list[dict[str, Any]] = data.get("departments", [])
    doctors: list[dict[str, Any]] = data.get("doctors", [])
    packages: list[dict[str, Any]] = data.get("health_packages", [])
    info_pages: list[dict[str, Any]] = data.get("info_pages", [])
    catalogs: dict[str, list[dict[str, str]]] = data.get("sitemap_catalogs", {})

    hospital_name = info.get("name", "Nepal Mediciti Hospital")
    location = info.get("location", "Nakhu, Bhaisepati, Lalitpur, Kathmandu Valley, Nepal")
    reception = info.get("reception_phone", "+977-01-421 7766")
    emergency = info.get("emergency_hotline", "1134")
    heli = info.get("heli_rescue_phone", "+977-9858 777 111")
    email = info.get("email", "info@nepalmediciti.com")
    opd_hours = info.get("opd_hours", "Sunday to Friday, 8:00 AM - 8:00 PM (Emergency & ICU 24/7)")
    website = info.get("website", "https://www.nepalmediciti.com")

    scraped_raw = data.get("scraped_at", "")
    try:
        synced_date = datetime.fromisoformat(scraped_raw.replace("Z", "+00:00")).strftime("%Y-%m-%d")
    except Exception:
        synced_date = scraped_raw[:10] or "2026-12-14"

    chunks: list[RagChunk] = []

    def add(chunk: RagChunk) -> None:
        chunk.question = _sanitize_text(chunk.question)
        chunk.answer = _clean_sentence_end(chunk.answer)
        chunk.key_facts = [_sanitize_text(f) for f in chunk.key_facts if _sanitize_text(f)]
        chunk.aliases = [_sanitize_text(a) for a in chunk.aliases if _sanitize_text(a)]
        chunks.append(chunk)

    # ------------------------------------------------------------------
    # SEC-01: About Nepal Mediciti Hospital, Facilities & Safety Standards
    # ------------------------------------------------------------------
    s1 = "SEC-01"
    s1_title = "About Nepal Mediciti Hospital, Facilities & Safety Standards"
    about_paras = _clean_paragraphs(_find_info_page(info_pages, "/about-nepal-mediciti"), skip_short=45)
    vision_paras = _clean_paragraphs(_find_info_page(info_pages, "/vision-and-values"), skip_short=45)
    model_paras = _clean_paragraphs(_find_info_page(info_pages, "/the-mediciti-model-of-care"), skip_short=45)
    quality_paras = _clean_paragraphs(_find_info_page(info_pages, "/quality-patient-safety"), skip_short=45)
    home_paras = _clean_paragraphs(_find_info_page(info_pages, "/"), skip_short=30)

    about_extra = " ".join(p for p in about_paras[1:4] if "about nepal mediciti" not in p.lower())
    add(
        RagChunk(
            chunk_id="SEC-01-01",
            section_id=s1,
            section_title=s1_title,
            category="Hospital Overview",
            topic="Location & What Nepal Mediciti Offers",
            question="What is Nepal Mediciti Hospital and where is it located?",
            aliases=[
                "where is mediciti hospital",
                "mediciti location bhaisepati",
                "which hospital is nepal mediciti",
                "nabh hospital in nepal",
                "directions to nepal mediciti",
            ],
            answer=(
                f"{hospital_name} is a large multi-specialty hospital in {location}, about 30 to 45 minutes from "
                "Tribhuvan International Airport (KTM). It is Nepal's first hospital to earn NABH International "
                "accreditation, meaning its medical care, hygiene, and safety follow strict global standards so "
                "patients can get complex surgeries and specialist care in Nepal without traveling abroad. "
                + (about_extra if about_extra else "")
            ),
            key_facts=[
                f"Address: {location}",
                "Accreditation: Nepal's 1st NABH International Accredited Hospital",
                "Distance from Kathmandu Airport (KTM): ~30-45 minutes",
                f"Official Website: {website}",
            ],
            source_url=f"{website}/about-nepal-mediciti",
        )
    )

    tia_note = next((p for p in home_paras if "त्रिभुवन" in p or "airport" in p.lower()), "")
    add(
        RagChunk(
            chunk_id="SEC-01-02",
            section_id=s1,
            section_title=s1_title,
            category="Hospital Facilities",
            topic="Beds, ICUs, Operation Theatres, Diagnostics & Helipads",
            question="What medical facilities, beds, ICUs, scans, and emergency equipment does Nepal Mediciti have?",
            aliases=[
                "how many beds in mediciti",
                "does mediciti have MRI CT scan",
                "ICU beds at mediciti",
                "helipad at mediciti",
                "category A lab",
                "ECMO life support nepal",
            ],
            answer=(
                f"{hospital_name} currently operates with 300 active hospital beds (expanding toward 750 beds), "
                "more than 75 Intensive Care Unit (ICU) beds, 17 modern sterile modular operation theatres with HEPA "
                "air filters, and up to 60 outpatient consultation rooms (OPDs). For tests and critical care, the "
                "hospital has a 3.0 Tesla Siemens Skyra MRI, CT scans, interventional radiology, a Category 'A' "
                "automated testing lab, ECMO heart-lung life support, brain surgery navigation systems, and both a "
                "rooftop helipad and a ground helipad for emergency air rescue. Nepal Mediciti also runs a clinic, "
                "information desk, and pharmacy service at Tribhuvan International Airport."
            ),
            key_facts=[
                "300 active beds (planned expansion to 750 beds) & 75+ ICU beds",
                "17 modular operation theatres with HEPA air filtration & up to 60 OPDs",
                "3.0 Tesla MRI, CT Scan, Mammography, Ultrasound & Category 'A' automated lab",
                "ECMO life support, neuro-navigation & rooftop + ground helipads",
                *(["Airport presence: Clinic, information desk & pharmacy at Tribhuvan International Airport"] if tia_note else []),
            ],
            source_url=f"{website}/about-nepal-mediciti",
        )
    )

    vision_summary = " ".join(vision_paras[:2])
    model_summary = " ".join(model_paras[:2])
    add(
        RagChunk(
            chunk_id="SEC-01-03",
            section_id=s1,
            section_title=s1_title,
            category="Care Philosophy",
            topic="Vision, Values & 5 Pillars of Care",
            question="What is Nepal Mediciti's approach to patient care and why do patients choose it?",
            aliases=[
                "mediciti model of care",
                "why choose nepal mediciti",
                "hospital vision and values",
                "5 pillars of mediciti",
            ],
            answer=(
                f"{hospital_name}'s vision is to promote a healthy and prosperous nation by making world-class "
                "treatment affordable and reachable inside Nepal. Its care model rests on five everyday pillars: "
                "experienced internationally trained doctors, modern hospital buildings, high-end diagnostic "
                "machines, step-by-step safety rules, and warm, respectful care for every patient and family. "
                + (vision_summary if vision_summary else model_summary)
            ),
            key_facts=[
                "Pillar 1: Exceptional Clinical Talent (40+ specialty & sub-specialty teams)",
                "Pillar 2: World-Class Infrastructure (300+ bed NABH-accredited campus)",
                "Pillar 3: Latest High-End Technology (diagnostics, modular OTs, modern imaging)",
                "Pillar 4: Caring Systems & Processes (protocol-driven safety checks)",
                "Pillar 5: Trust-Based Compassionate Care (patient-first culture)",
            ],
            source_url=f"{website}/the-mediciti-model-of-care",
        )
    )

    safety_highlights = " ".join(quality_paras[:4])
    add(
        RagChunk(
            chunk_id="SEC-01-04",
            section_id=s1,
            section_title=s1_title,
            category="Quality & Safety",
            topic="NABH Accreditation, Infection Control & Patient Safety",
            question="How does Nepal Mediciti keep patients safe from infections, medication mistakes, and falls?",
            aliases=[
                "hospital infection control",
                "patient safety standards",
                "NABH international accreditation",
                "is mediciti safe",
                "awards nepal mediciti",
            ],
            answer=(
                f"As Nepal's first NABH International accredited hospital, {hospital_name} tracks safety every day "
                "across every ward and shift. Bedside hand-hygiene checks and strict care bundles protect patients "
                "from hospital infections after surgery or on ventilators. Every admitted patient is checked for fall "
                "risk (with bed alarms, non-slip floors, and walking assistance when needed), staff follow structured "
                "shift handovers to avoid medication mix-ups, and any staff member can confidentially report a safety "
                "concern for immediate review. "
                + (safety_highlights if safety_highlights else "")
            ),
            key_facts=[
                "First hospital in Nepal with ongoing NABH International accreditation",
                "Strict bedside hand hygiene & surgical/ICU infection prevention bundles",
                "Admission fall-risk screening, bed alarms & non-slip flooring",
                "Recognized for NABH International Accreditation, Excellence in Remote Health Care, and Excellence in Patient Safety",
            ],
            source_url=f"{website}/quality-patient-safety",
        )
    )

    # ------------------------------------------------------------------
    # SEC-02: Contact Numbers, Opening Hours, Emergency & Visitor Rules
    # ------------------------------------------------------------------
    s2 = "SEC-02"
    s2_title = "Contact Numbers, Opening Hours, Emergency & Visitor Rules"

    add(
        RagChunk(
            chunk_id="SEC-02-01",
            section_id=s2,
            section_title=s2_title,
            category="Hours & Timings",
            topic="OPD Timings, Saturday & 24/7 Emergency Hours",
            question="What time does Nepal Mediciti open? Is it open on Saturday or at night?",
            aliases=[
                "OPD opening hours",
                "is mediciti open on saturday",
                "what time does OPD close",
                "emergency hours",
                "hospital visiting hours",
            ],
            answer=(
                f"Regular Outpatient Department (OPD) consultations at {hospital_name} run from Sunday to Friday, "
                "8:00 AM to 8:00 PM. Emergency Medicine, Trauma Care, Ambulance Rescue, and Intensive Care Units (ICU) "
                "are open 24 hours a day, 7 days a week—including Saturdays and public holidays. Some specific doctors "
                "may also hold scheduled Saturday clinics depending on the live roster."
            ),
            key_facts=[
                f"General OPD Hours: {opd_hours}",
                "Emergency, Trauma & ICU: Open 24/7 (including Saturdays & holidays)",
                "Friday appointments can receive a same-day QR visitor gate pass online",
            ],
            source_url=f"{website}/contact-mediciti-the-best-hospital-in-kathmandu-nepal",
            live_data_note="Check the live hospital booking database/API for exact consultation slots of a specific doctor on any date.",
        )
    )

    add(
        RagChunk(
            chunk_id="SEC-02-02",
            section_id=s2,
            section_title=s2_title,
            category="Contact Directory",
            topic="Phone Numbers, Extensions & Email Addresses",
            question="What are the phone numbers, emergency helpline, and email address for Nepal Mediciti?",
            aliases=[
                "mediciti phone number",
                "hospital contact number",
                "emergency number 1134",
                "visa medical phone number",
                "mediciti email address",
            ],
            answer=(
                f"You can call {hospital_name} reception at {reception} for general inquiries and appointments. "
                f"For medical emergencies inside Nepal, dial the 24/7 short hotline {emergency}. For helicopter air "
                f"rescue, call {heli}. For Immigration / Visa Medical Examinations (IME), call 01-4217766 (Extension 1971) "
                f"or email mime@nepalmediciti.com. General inquiries can be sent to {email}."
            ),
            key_facts=[
                f"General Reception & Appointments: {reception}",
                f"24/7 Emergency Hotline (Nepal): {emergency}",
                f"Heli-Ambulance & Air Rescue: {heli}",
                "Visa Medical (IME) Desk: 01-4217766 Ext. 1971 | mime@nepalmediciti.com",
                f"General Email: {email}",
                f"Location: {location}",
            ],
            source_url=f"{website}/contact-mediciti-the-best-hospital-in-kathmandu-nepal",
        )
    )

    add(
        RagChunk(
            chunk_id="SEC-02-03",
            section_id=s2,
            section_title=s2_title,
            category="Emergency & Rescue",
            topic="24/7 Emergency, Ground Ambulance & Helicopter Rescue",
            question="Does Nepal Mediciti have 24/7 emergency care, ambulance, and helicopter rescue services?",
            aliases=[
                "ambulance number nepal",
                "air ambulance mediciti",
                "heli rescue nepal",
                "helicopter evacuation",
                "accident emergency room",
            ],
            answer=(
                f"Yes. {hospital_name} runs a 24/7 Emergency and Trauma department equipped for heart attacks, strokes, "
                "road accidents, breathing emergencies, and critical illness. The hospital operates both road ambulances "
                "and dedicated helicopter air-ambulance evacuation from anywhere in Nepal, landing directly on the "
                f"hospital's rooftop or ground helipad. In an emergency, call {emergency} or {heli} right away."
            ),
            key_facts=[
                f"24/7 Emergency Hotline: {emergency}",
                f"Heli-Ambulance Rescue: {heli}",
                "Has both a rooftop helipad and a ground helipad for direct patient transfer",
            ],
            source_url=f"{website}/about-nepal-mediciti",
        )
    )

    gate_paras = _clean_paragraphs(_find_info_page(info_pages, "/gate-pass"), skip_short=10)
    add(
        RagChunk(
            chunk_id="SEC-02-04",
            section_id=s2,
            section_title=s2_title,
            category="Visitor Rules",
            topic="QR Visitor Gate Pass & Inpatient Visiting",
            question="How do visitors get a gate pass to enter Nepal Mediciti Hospital?",
            aliases=[
                "visitor gate pass",
                "QR gate pass mediciti",
                "hospital visiting rules",
                "inpatient visitor pass",
                "friday gate pass",
            ],
            answer=(
                f"To keep inpatient wards and ICUs safe, {hospital_name} uses a QR visitor gate pass system. "
                "Patients and visitors can fill in their details online at nepalmediciti.com/gate-pass to receive a "
                "QR pass and show it at the security gate on the day of their visit. Visitors who book a Friday "
                "appointment with one or more doctors can get a same-day gate pass, while inpatient visitor passes "
                "are also issued at hospital reception. "
                + (" ".join(gate_paras) if gate_paras else "")
            ),
            key_facts=[
                f"Online QR Gate Pass Portal: {website}/gate-pass",
                "Show your QR pass at the security gate on your visit day",
                "In-patient visitor passes are issued at reception",
            ],
            source_url=f"{website}/gate-pass",
        )
    )

    bipanna_paras = _clean_paragraphs(_find_info_page(info_pages, "/Home/Bipanna"), skip_short=10)
    add(
        RagChunk(
            chunk_id="SEC-02-05",
            section_id=s2,
            section_title=s2_title,
            category="Financial Welfare",
            topic="Bipanna Underprivileged Patient Support Program",
            question="Does Nepal Mediciti provide support for underprivileged or Bipanna patients?",
            aliases=[
                "bipanna patient support",
                "poor patient treatment help",
                "government welfare discount mediciti",
                "bipanna list nepal mediciti",
            ],
            answer=(
                f"Yes. {hospital_name} runs a Bipanna support program for eligible underprivileged patients under "
                "hospital and government welfare guidelines, and publishes official lists of supported Bipanna patients "
                "on its website. Patients and families seeking Bipanna eligibility information can check the portal "
                f"or speak with the hospital help desk on {reception}."
            ),
            key_facts=[
                f"Bipanna Patient Portal: {website}/Home/Bipanna",
                *(bipanna_paras[:1] if bipanna_paras else []),
            ],
            source_url=f"{website}/Home/Bipanna",
        )
    )

    # ------------------------------------------------------------------
    # SEC-03: Booking Appointments, Online Video Consultations, Second Opinion & Lab Reports
    # ------------------------------------------------------------------
    s3 = "SEC-03"
    s3_title = "Booking Appointments, Online Video Consultations, Second Opinion & Lab Reports"

    add(
        RagChunk(
            chunk_id="SEC-03-01",
            section_id=s3,
            section_title=s3_title,
            category="Appointments",
            topic="How to Book an OPD Doctor Visit",
            question="How can I book an appointment with a doctor at Nepal Mediciti?",
            aliases=[
                "book appointment mediciti",
                "doctor appointment online",
                "how to see a doctor",
                "appointment phone number",
                "AI booking agent",
            ],
            answer=(
                f"You can book an OPD appointment at {hospital_name} in four easy ways: (1) online through the "
                "website by searching for a doctor or specialty and picking a date and time slot on their calendar, "
                "(2) using the Self Symptom Checker if you are unsure which department to visit, (3) calling hospital "
                f"reception at {reception}, or (4) booking directly through the hospital's AI appointment booking assistant."
            ),
            key_facts=[
                f"Reception Booking Phone: {reception}",
                f"Self Symptom Checker: {website}/doctor-mediciti/self-symptom-checker",
                "Doctor profile pages display Morning and Afternoon appointment slots on an interactive calendar",
            ],
            source_url=f"{website}/patient-services",
            live_data_note="Real-time doctor schedules, open appointment slots, and consultation fees in NPR are queried from the live hospital database/API.",
        )
    )

    tele_paras = _clean_paragraphs(_find_info_page(info_pages, "/online-doctor-consultation-nepal"), skip_short=15)
    add(
        RagChunk(
            chunk_id="SEC-03-02",
            section_id=s3,
            section_title=s3_title,
            category="Telemedicine",
            topic="Online Video Doctor Consultation",
            question="Can I talk to a Nepal Mediciti doctor on video call from home? How does online consultation work?",
            aliases=[
                "online doctor consultation",
                "video call doctor",
                "telemedicine nepal",
                "mediciti anywhere",
                "virtual consultation",
                "will I get a prescription online",
            ],
            answer=(
                f"Yes. {hospital_name} offers secure online video doctor consultations so you can speak with the same "
                "hospital specialists from home using your phone or laptop—no special app download is needed. Simply "
                "choose a department or doctor and a preferred date and time; the hospital emails you a secure video-call "
                "link right away. After the call, you receive medical advice, an e-prescription, and a follow-up plan. "
                "Online consults are ideal for routine non-emergency questions, second opinions, treatment planning, and "
                "ongoing follow-ups, but emergencies should go straight to Emergency (1134)."
            ),
            key_facts=[
                "Step 1: Choose a department/doctor and preferred date & time",
                "Step 2: Receive a secure video-call link by email (joins on phone or laptop browser, no app needed)",
                "Step 3: Consult your specialist online and receive advice, e-prescription & follow-up plan",
                "What to prepare: quiet private space, phone/laptop with camera, stable internet, and past reports/prescriptions",
                "Not for medical emergencies — for urgent symptoms call 1134 immediately",
            ],
            source_url=f"{website}/online-doctor-consultation-nepal",
        )
    )

    # Second opinion note: live /second-opinion route renders an SPA error boundary on the site,
    # so we ground cleanly in verified homepage & telemedicine info without any error text.
    second_op_home = next((p for p in home_paras if "second opinion" in p.lower() or "independent expert review" in p.lower()), "")
    add(
        RagChunk(
            chunk_id="SEC-03-03",
            section_id=s3,
            section_title=s3_title,
            category="Second Opinion",
            topic="Medical Second Opinion Review",
            question="Can I get a second opinion on my medical reports or diagnosis from Nepal Mediciti doctors?",
            aliases=[
                "second opinion doctor",
                "review my medical reports",
                "expert diagnosis review",
                "check another doctor opinion",
            ],
            answer=(
                f"Yes. {hospital_name} allows patients to share their existing medical reports and get an independent "
                "expert review from hospital specialists—either in person or through an online video tele-consultation. "
                + (second_op_home + " " if second_op_home else "")
                + f"For guidance on submitting reports for a second opinion, contact reception at {reception} or email {email}."
            ),
            key_facts=[
                f"Second Opinion Page: {website}/second-opinion",
                f"Can also be arranged via Video Tele-Consultation ({website}/online-doctor-consultation-nepal)",
                f"Assistance: {reception} | {email}",
            ],
            source_url=f"{website}/online-doctor-consultation-nepal",
        )
    )

    add(
        RagChunk(
            chunk_id="SEC-03-04",
            section_id=s3,
            section_title=s3_title,
            category="Lab Reports",
            topic="Downloading Blood & Diagnostic Reports Online",
            question="How do I check and download my blood test or lab reports online from Nepal Mediciti?",
            aliases=[
                "lab report download",
                "check blood test result online",
                "SID number lab report",
                "pathology report password",
                "diagnostic report portal",
            ],
            answer=(
                f"You can view and download your {hospital_name} laboratory reports online at "
                f"{website}/lab-reports anytime from anywhere. On the portal, enter your SID (Sample Number) and "
                "the password printed on your hospital laboratory bill or receipt."
            ),
            key_facts=[
                f"Online Lab Report Portal: {website}/lab-reports",
                "Required credentials: SID (Sample Number) + Password printed on your lab bill/receipt",
            ],
            source_url=f"{website}/lab-reports",
            live_data_note="Individual patient lab test results and statuses are private live records queried securely with SID and password.",
        )
    )

    hra_paras = _clean_paragraphs(_find_info_page(info_pages, "/health-risk-assessment"), skip_short=15)
    hra_checks = [
        p for p in hra_paras
        if any(k in p.lower() for k in ("check", "risk", "snapshot"))
        and "self-check" not in p.lower()
        and len(p) < 70
    ]
    add(
        RagChunk(
            chunk_id="SEC-03-05",
            section_id=s3,
            section_title=s3_title,
            category="Self-Assessment Tools",
            topic="Free Online Health Risk Check & Self Symptom Checker",
            question="Does Nepal Mediciti have an online health risk check or symptom checker?",
            aliases=[
                "health risk assessment",
                "self symptom checker",
                "free diabetes heart risk check",
                "which doctor for my symptoms",
            ],
            answer=(
                f"Yes. {hospital_name} offers two free online self-check tools: (1) a 2-to-3 minute private Health Risk "
                "Assessment covering 9 health areas—Heart & Circulation, Type 2 Diabetes, Stroke, Fatty Liver & Metabolic "
                "health, Lung & Breathing, Stress & Wellbeing, Bone Health & Osteoporosis, Sleep & Snoring, and Kidney "
                "health; and (2) a Self Symptom Checker to help match your symptoms to the right specialty. These tools "
                "are for general health awareness only and are not a medical diagnosis—please consult a doctor for personal advice."
            ),
            key_facts=[
                f"Health Risk Assessment: {website}/health-risk-assessment (2-3 min free check)",
                f"Self Symptom Checker: {website}/doctor-mediciti/self-symptom-checker",
                *(["9 Health Checks: " + ", ".join(hra_checks)] if hra_checks else []),
                "Awareness only — not a substitute for an in-person or video doctor consultation",
            ],
            source_url=f"{website}/health-risk-assessment",
        )
    )

    # ------------------------------------------------------------------
    # SEC-04: Insurance Partners, Cashless Treatment & Payment Options
    # ------------------------------------------------------------------
    s4 = "SEC-04"
    s4_title = "Insurance Partners, Cashless Treatment & Payment Options"
    ins_paras = _clean_paragraphs(_find_info_page(info_pages, "/international-patient/insurance"), skip_short=10)

    add(
        RagChunk(
            chunk_id="SEC-04-01",
            section_id=s4,
            section_title=s4_title,
            category="Health Insurance",
            topic="Domestic & International Insurance Partners",
            question="Which insurance companies and rescue assistance providers does Nepal Mediciti accept?",
            aliases=[
                "insurance list mediciti",
                "health insurance accepted",
                "cashless insurance nepal",
                "travel insurance mediciti",
                "IGI Prudential Siddhartha Blue Cross",
            ],
            answer=(
                f"{hospital_name} works with domestic insurers, international insurers/TPAs, and emergency assistance "
                "companies to support cashless or coordinated billing. Listed partner insurers include IGI Prudential "
                "Insurance, Siddhartha Insurance, Blue Cross Blue Shield Global Solution, FMC Network UAE MC LLC, "
                "United Health Care Global Expatriate (UHC GLOBAL), International Medical Group (IMG), Asia Rescue & "
                "Medical Services Pvt. Ltd. (ARMS), and Roy Medical Assistance. Assistance partners include Air Dynasty "
                "Heli Rescue, Nepal Rescue and Medical Assistance (NRMA), Kathmandu Travel and Tours, ERA International "
                "Hospital, On Call International, and AMA Global Assistance. If your insurer is not listed, the hospital "
                "team can still check your policy."
            ),
            key_facts=[
                "Domestic / Regional Insurers: IGI Prudential Insurance, Siddhartha Insurance",
                "International Insurers / TPAs: Blue Cross Blue Shield Global Solution, FMC Network UAE MC LLC, UHC Global Expatriate, IMG, ARMS, Roy Medical Assistance",
                "Assistance Companies: Air Dynasty Heli Rescue, NRMA, Kathmandu Travel and Tours, ERA International Hospital, On Call International, AMA Global Assistance",
            ],
            source_url=f"{website}/international-patient/insurance",
        )
    )

    add(
        RagChunk(
            chunk_id="SEC-04-02",
            section_id=s4,
            section_title=s4_title,
            category="Cashless Billing",
            topic="How Cashless Insurance Treatment Works",
            question="How do I use cashless health insurance at Nepal Mediciti Hospital?",
            aliases=[
                "cashless treatment steps",
                "pre authorization insurance",
                "how to claim insurance at mediciti",
                "direct billing insurance",
            ],
            answer=(
                f"To use cashless insurance at {hospital_name}, share your insurer name and policy details with the "
                "hospital before you arrive (or at the insurance desk). The hospital team checks your policy coverage "
                "and requests pre-authorization from your insurer. Once approved, covered medical expenses are billed "
                "directly to your insurance provider."
            ),
            key_facts=[
                "Step 1: Send your insurer and policy details before arrival",
                "Step 2: Hospital team verifies coverage and gets pre-authorization",
                "Step 3: Receive treatment with approved expenses billed directly to your insurer",
                f"Policy verification help: {reception} | {email}",
            ],
            source_url=f"{website}/international-patient/insurance",
        )
    )

    add(
        RagChunk(
            chunk_id="SEC-04-03",
            section_id=s4,
            section_title=s4_title,
            category="Payments",
            topic="Payment Methods & Billing Rules",
            question="What payment methods are accepted at Nepal Mediciti (cash, eSewa, Khalti, cards, cheques)?",
            aliases=[
                "esewa khalti payment",
                "does mediciti accept cheque",
                "how to pay hospital bill",
                "payment options mediciti",
            ],
            answer=(
                f"At {hospital_name}, payments at the Visa/Immigration Medical Examination (IME) clinic are accepted "
                "by cash, eSewa, or Khalti only—cheques are not accepted. For wellness packages and general hospital "
                "services, patients can pay online during checkout or at hospital reception. All fees and estimates in "
                "Nepal are denominated in Nepalese Rupees (NPR)."
            ),
            key_facts=[
                "Currency: Nepalese Rupees (NPR)",
                "Visa/IME Clinic: Cash, eSewa, or Khalti only (cheques are NOT accepted)",
                "Wellness Packages: Secure online checkout or payment at hospital reception",
            ],
            source_url=f"{website}/IME/VisaAppointment",
        )
    )

    # ------------------------------------------------------------------
    # SEC-05: Visa Medical Checkup (IME — Australia, New Zealand & Japan)
    # ------------------------------------------------------------------
    s5 = "SEC-05"
    s5_title = "Visa Medical Checkup (IME — Australia, New Zealand & Japan)"
    ime_paras = _clean_paragraphs(_find_info_page(info_pages, "/IME/VisaAppointment"), skip_short=15)

    add(
        RagChunk(
            chunk_id="SEC-05-01",
            section_id=s5,
            section_title=s5_title,
            category="Visa Medical (IME)",
            topic="Authorized Countries & Panel Physicians",
            question="Does Nepal Mediciti do visa medical checkups (IME) for Australia, New Zealand, or Japan?",
            aliases=[
                "visa medical nepal mediciti",
                "Australia visa medical test",
                "New Zealand visa medical",
                "Japan visa medical",
                "IME appointment mediciti",
                "e-medical panel doctor",
            ],
            answer=(
                f"Yes. {hospital_name} in Bhaisepati, Lalitpur is an authorized panel center for Immigration Medical "
                "Examinations (IME) for Australia, New Zealand, and Japan. Certified panel physicians conduct the "
                "screenings according to embassy health requirements, and test selection depends on your visa category "
                "and referral letter."
            ),
            key_facts=[
                "Authorized Countries: Australia, New Zealand, and Japan",
                "Required tests depend on your visa referral letter (e.g., 501 Medical Exam, 502 Chest X-ray for age 11+, 705 Serum Creatinine blood test)",
                f"Booking Portal: {website}/IME/VisaAppointment",
            ],
            source_url=f"{website}/IME/VisaAppointment",
        )
    )

    add(
        RagChunk(
            chunk_id="SEC-05-02",
            section_id=s5,
            section_title=s5_title,
            category="Visa Medical (IME)",
            topic="Required Documents, Step-by-Step Clinic Process & Privacy",
            question="What documents do I need for a visa medical checkup, and what happens during the appointment?",
            aliases=[
                "documents for australia medical",
                "what happens in visa medical exam",
                "chaperone pregnant x-ray visa medical",
                "501 502 705 medical codes",
            ],
            answer=(
                f"When you visit {hospital_name} for your visa medical checkup, bring your original passport, your "
                "referral letter, and your declaration form. After registration and ID verification, staff measure your "
                "height, weight, and blood pressure, take a Serum Creatinine blood test (Code 705), perform an external "
                "physical and vision exam (Code 501), and take a Chest X-ray (Code 502 for applicants over age 11). "
                "Gowns and private rooms are provided for both male and female applicants, chaperones are offered to "
                "everyone, children must be examined with a guardian present, and pregnant women can choose to defer "
                "their Chest X-ray until after delivery after discussing with the panel physician."
            ),
            key_facts=[
                "Bring: Original passport, visa Referral Letter, and Declaration form",
                "Test Codes: 501 (Medical & vision exam), 502 (Chest X-ray, age 11+), 705 (Serum Creatinine)",
                "Privacy: Gowns provided, chaperone offered, guardian required for all children",
                "Pregnancy: Chest X-ray can be deferred until after delivery (consult the panel physician)",
            ],
            source_url=f"{website}/IME/VisaAppointment",
        )
    )

    add(
        RagChunk(
            chunk_id="SEC-05-03",
            section_id=s5,
            section_title=s5_title,
            category="Visa Medical (IME)",
            topic="Clinic Waiting Time & Electronic Report Submission",
            question="How long does the visa medical checkup take and how do I get my report?",
            aliases=[
                "how long visa medical takes",
                "e-medical report time",
                "do I collect visa medical report",
                "department of home affairs report",
            ],
            answer=(
                f"The visa medical exam, blood test, and X-ray at {hospital_name} usually take about 2 to 3 hours in "
                "the clinic. You do not need to come back to collect a paper report—in most cases, the hospital sends "
                "your results electronically via e-Medical to the Department of Home Affairs within 3 working days. "
                "If anything abnormal appears in your exam or tests, the panel physician informs you during your visit."
            ),
            key_facts=[
                "Clinic Visit Duration: Usually 2-3 hours",
                "Report Delivery: Sent electronically via e-Medical in ~3 working days (no paper pickup needed)",
                "Abnormal results are communicated directly by the panel physician; MOC may request follow-up tests by email",
            ],
            source_url=f"{website}/IME/VisaAppointment",
        )
    )

    add(
        RagChunk(
            chunk_id="SEC-05-04",
            section_id=s5,
            section_title=s5_title,
            category="Visa Medical (IME)",
            topic="TB Screening Rules for Children & Abnormal X-Ray Follow-up",
            question="What are the TB testing rules for children or abnormal Chest X-rays during a visa medical?",
            aliases=[
                "child TB test australia visa",
                "Mantoux test 48 72 hours",
                "IGRA blood test TB",
                "IOM Baluwatar sputum test 8 weeks",
            ],
            answer=(
                f"During a visa medical checkup at {hospital_name}, for permanent or provisional visas, children aged "
                "2 to 11 years require tuberculosis (TB) screening using either a Mantoux skin test or an IGRA blood "
                "test. Because the Mantoux skin test is read 48 to 72 hours after the injection, the child must stay in "
                "Kathmandu until the final reading at the Immigration Clinic. If an adult or child Chest X-ray shows an "
                "abnormality, sputum smear and culture tests are done at IOM Baluwatar, Kathmandu (a TB culture takes "
                "8 weeks for results); there is no extra charge for authorized TB tests and treatment, as it is "
                "included in the hospital bill."
            ),
            key_facts=[
                "Children aged 2-11 (permanent/provisional visas): Mantoux skin test (read after 48-72 hours) or IGRA blood test",
                "Children taking Mantoux must NOT leave Kathmandu until the 48-72 hour final report is recorded",
                "Sputum TB smear & culture (if X-ray abnormal): Conducted at IOM, Baluwatar (culture takes 8 weeks, no extra fee)",
            ],
            source_url=f"{website}/IME/VisaAppointment",
        )
    )

    add(
        RagChunk(
            chunk_id="SEC-05-05",
            section_id=s5,
            section_title=s5_title,
            category="Visa Medical (IME)",
            topic="IME Contact, Payment Rules & Anti-Fraud Policy",
            question="How do I contact the Visa Medical (IME) desk at Nepal Mediciti and how can I pay?",
            aliases=[
                "IME phone extension 1971",
                "mime@nepalmediciti.com",
                "IME payment esewa khalti cash",
                "visa medical feedback",
            ],
            answer=(
                f"You can reach {hospital_name}'s Immigration Medical Examination (IME) clinic on 01-4217766 "
                "(Extension 1971) or by email at mime@nepalmediciti.com. Payment is accepted by cash, eSewa, or Khalti "
                "only (cheques are not accepted). Any fraudulent activity during a visa medical exam is reported "
                "directly to the Department of Home Affairs."
            ),
            key_facts=[
                "IME Phone: 01-4217766 Extension 1971 | Email: mime@nepalmediciti.com",
                "Accepted Payment: Cash, eSewa, or Khalti only (no cheques)",
                "Anti-fraud policy: Fraudulent behavior is reported directly to the Department of Home Affairs",
            ],
            source_url=f"{website}/IME/VisaAppointment",
        )
    )

    # ------------------------------------------------------------------
    # SEC-06: International Patients & Medical Travel Guide
    # ------------------------------------------------------------------
    s6 = "SEC-06"
    s6_title = "International Patients & Medical Travel Guide"

    add(
        RagChunk(
            chunk_id="SEC-06-01",
            section_id=s6,
            section_title=s6_title,
            category="International Care",
            topic="10-Step International Patient Support & Airport Pickup",
            question="What services does Nepal Mediciti provide for patients traveling from outside Nepal?",
            aliases=[
                "international patient desk",
                "medical tourism nepal",
                "airport pickup mediciti",
                "interpreter language help",
                "care buddy mediciti",
            ],
            answer=(
                f"{hospital_name} has a dedicated 24/7 International Patient Help Desk that handles your journey before, "
                "during, and after treatment. Support covers 10 steps: reviewing your past medical reports, setting up a "
                "pre-travel online video consultation, providing a clear treatment cost estimate, issuing medical visa "
                "invitation letters, complimentary pick-up and drop-off from Tribhuvan International Airport (roughly "
                "30 to 45 minutes away), multilingual interpreters, express check-in, a personal Care Buddy, help with "
                "nearby hotels and vegetarian/non-vegetarian meals, and follow-up video calls after you return home."
            ),
            key_facts=[
                "Before Arrival: Report review, pre-travel video consult, cost estimate & medical visa invitation letter",
                "Arrival & Stay: Free airport pick-up/drop (KTM airport ~30-45 min away), express check-in, interpreters, Care Buddy, hotel & meal help",
                "After Discharge: Follow-up teleconsultations once you return home",
            ],
            source_url=f"{website}/international-patient",
        )
    )

    add(
        RagChunk(
            chunk_id="SEC-06-02",
            section_id=s6,
            section_title=s6_title,
            category="International Care",
            topic="Requesting a Treatment Cost Estimate",
            question="Can international patients get a treatment cost estimate before traveling to Nepal?",
            aliases=[
                "request treatment estimate",
                "surgery cost estimate mediciti",
                "how much does treatment cost",
            ],
            answer=(
                f"Yes. You can request a free, no-obligation treatment estimate from {hospital_name}. Share details of "
                "your medical condition and attach any available reports; hospital specialists will review your case "
                "and build a transparent cost plan, and a coordinator will contact you with the estimate and next steps."
            ),
            key_facts=[
                f"Estimate Request Page: {website}/international-patient/request-estimate",
                "3-step process: (1) Share condition & reports -> (2) Specialist review -> (3) Coordinator shares transparent estimate",
            ],
            source_url=f"{website}/international-patient/request-estimate",
        )
    )

    add(
        RagChunk(
            chunk_id="SEC-06-03",
            section_id=s6,
            section_title=s6_title,
            category="International Care",
            topic="Pre-Travel Checklist & Documents",
            question="What should international patients prepare before traveling to Nepal Mediciti?",
            aliases=[
                "medical travel checklist",
                "passport validity medical visa nepal",
                "documents for international patient",
            ],
            answer=(
                f"Before traveling to {hospital_name}, keep a passport valid for at least 6 months, request a medical "
                "visa invitation letter from the International Patient Desk if needed, bring copies of your medical "
                "records, test reports, and current medication list (with English translations if needed—the desk can "
                "help arrange translation), and carry your insurance policy details or payment funds."
            ),
            key_facts=[
                "Passport valid for at least 6 months",
                "Medical visa documents (hospital provides invitation letters & extension support)",
                "Medical records, reports, prescriptions & current medication list (English translation supported)",
                "Insurance details or sufficient funds for care",
            ],
            source_url=f"{website}/international-patient/plan-your-trip",
        )
    )

    # ------------------------------------------------------------------
    # SEC-07: Preventive Health Checkup Packages
    # ------------------------------------------------------------------
    s7 = "SEC-07"
    s7_title = "Preventive Health Checkup Packages"

    add(
        RagChunk(
            chunk_id="SEC-07-01",
            section_id=s7,
            section_title=s7_title,
            category="Health Checkups",
            topic="Overview of Preventive Health Packages",
            question="What full-body and preventive health checkup packages does Nepal Mediciti offer?",
            aliases=[
                "full body checkup mediciti",
                "health checkup packages",
                "wellness package list",
                "health checkup price",
            ],
            answer=(
                f"{hospital_name} offers {len(packages)} preventive health checkup packages designed for early "
                "detection across general wellness, executive health, heart health, blood pressure, diabetes, weight "
                "management, women's health (below and above age 40), and children's health. Every package includes "
                "NABH-accredited lab/imaging tests and a physician review of your reports."
            ),
            key_facts=[
                f"Total Packages Available: {len(packages)} wellness & specialty screening packages",
                "Includes: General/Basic/Comprehensive, Bronze & Executive (Male/Female, with/without BMD), Cardiac, Hypertensive, Obesity, Diabetes (Basic/Advance, with/without BMD), Women Health (<40 & >40), and Paediatric (Standard/Advance)",
                f"Website Catalog: {website}/Health-Packages/Wellness",
            ],
            source_url=f"{website}/Health-Packages/Wellness",
            live_data_note="Current package prices in NPR, active discounts, and booking availability are stored in and queried from the live hospital database/API.",
        )
    )

    def _pkg_bucket(name: str) -> str:
        low = name.lower()
        if "paediatric" in low or "pediatric" in low:
            return "children"
        if "women" in low:
            return "women"
        if "cardiac" in low or "hypertensive" in low:
            return "heart"
        if "diabetes" in low or "obesity" in low:
            return "diabetes_weight"
        return "general_exec"

    pkg_groups: list[tuple[str, str, str, list[str], str]] = [
        (
            "general_exec",
            "General, Bronze & Executive Full-Body Checkup Packages",
            "Which general and executive full-body checkup packages are offered at Nepal Mediciti?",
            ["basic health package", "comprehensive health package", "executive package", "bronze package", "full body checkup"],
            f"{hospital_name} offers routine and executive full-body checkups for adults, including Basic Health Package, Comprehensive Health Package, Bronze Package (Male and Female), Executive Package (Male and Female, standard and with Bone Mineral Density / BMD), and Executive Package Male (Plus, with/without BMD).",
        ),
        (
            "heart",
            "Heart & Blood Pressure Checkup Packages",
            "What heart and blood pressure screening packages are available at Nepal Mediciti?",
            ["cardiac checkup package", "heart test package", "hypertensive package", "blood pressure checkup"],
            f"For heart and blood pressure screening, {hospital_name} offers the Standard Cardiac Checkup Package, Advance Cardiac Checkup Package, and Hypertensive Package—combining heart tracing (ECG), ultrasound/echo, cholesterol, kidney/liver checks, and specialist consultation.",
        ),
        (
            "diabetes_weight",
            "Diabetes & Weight (Obesity) Health Packages",
            "What diabetes and obesity checkup packages does Nepal Mediciti provide?",
            ["diabetes package", "sugar checkup package", "obesity package", "BMD bone scan diabetes"],
            f"For blood sugar and weight-related health screening, {hospital_name} provides the Obesity Package (with/without BMD), Basic Diabetes Package for Male and Female (with/without BMD), and Advance Diabetes Package for Male and Female (with/without BMD). Packages with BMD also measure bone calcium/mineral density.",
        ),
        (
            "women",
            "Women's Health Checkup Packages (Under 40 & Over 40)",
            "What preventive health checkup packages are available specifically for women at Nepal Mediciti?",
            ["women health package", "ladies full body checkup", "women above 40 checkup", "pap smear breast screening"],
            f"{hospital_name} offers dedicated women's screening packages tailored by age: Women Health Package (below 40), Women Health Package (above 40), and Women Health Package (above 40) with BMD bone density scanning.",
        ),
        (
            "children",
            "Children's (Paediatric) Health Checkup Packages",
            "Are there health checkup packages for children at Nepal Mediciti?",
            ["child health checkup", "paediatric package", "kids health screening"],
            f"Yes. {hospital_name} provides two preventive screening packages for children: the Standard Paediatric Package and the Advance Paediatric Package.",
        ),
    ]

    for idx, (bucket_key, topic, question, aliases, intro) in enumerate(pkg_groups, start=2):
        group_pkgs = [p for p in packages if _pkg_bucket(p.get("name", "")) == bucket_key]
        if not group_pkgs:
            continue
        facts: list[str] = []
        for p in group_pkgs:
            tests = [
                _sanitize_text(t)
                for t in p.get("included_tests", [])
                if _sanitize_text(t) and "package" not in t.lower()
            ]
            test_str = ", ".join(tests)
            desc_clean = _sanitize_text(p.get("description", ""))
            # Keep first sentence of description so chunk stays crisp and complete
            first_sent = desc_clean.split(". ")[0].rstrip(".") + "." if desc_clean else ""
            if test_str:
                facts.append(f"{p['name']}: {first_sent} Key tests: {test_str}")
            else:
                facts.append(f"{p['name']}: {first_sent}")

        add(
            RagChunk(
                chunk_id=f"SEC-07-0{idx}",
                section_id=s7,
                section_title=s7_title,
                category="Health Checkups",
                topic=topic,
                question=question,
                aliases=aliases,
                answer=intro,
                key_facts=facts,
                source_url=group_pkgs[0].get("url", f"{website}/Health-Packages/Wellness"),
                live_data_note="Query the live hospital database/API for current NPR prices, offers, and slot booking.",
            )
        )

    # Package preparation chunk
    all_prep_tips: list[str] = []
    seen_prep: set[str] = set()
    for p in packages:
        for tip in p.get("preparation_tips", []):
            ct = _sanitize_text(tip)
            if ct and ct.lower() not in seen_prep:
                seen_prep.add(ct.lower())
                all_prep_tips.append(ct)
    if not all_prep_tips:
        all_prep_tips = [
            "Fast for 8 to 12 hours before fasting blood sugar, HbA1c, lipid profile, or insulin blood tests.",
            "Avoid fatty or sugary foods, alcohol, and caffeine for 24 hours before testing.",
            "Drink plenty of water before urine tests and abdominal/pelvic ultrasound scans.",
            "Avoid heavy exercise right before ECG and blood tests.",
        ]
    add(
        RagChunk(
            chunk_id="SEC-07-07",
            section_id=s7,
            section_title=s7_title,
            category="Health Checkups",
            topic="How to Prepare for a Health Checkup",
            question="How should I prepare before coming for a health checkup package (fasting, water, food)?",
            aliases=[
                "health checkup fasting rules",
                "how many hours fasting before blood test",
                "do and dont before full body checkup",
            ],
            answer=(
                f"To get accurate test results during a health checkup at {hospital_name}, follow fasting, hydration, "
                "and rest instructions carefully before arriving at the lab."
            ),
            key_facts=all_prep_tips[:8],
            source_url=f"{website}/Health-Packages/Wellness",
        )
    )

    # ------------------------------------------------------------------
    # SEC-08: Which Department Should I Visit? — Symptoms & All 37 Departments
    # ------------------------------------------------------------------
    s8 = "SEC-08"
    s8_title = "Which Department Should I Visit? — Everyday Symptom Guide & All Departments"

    symptom_groups = _group_symptoms_by_system(catalogs.get("symptoms", []))
    for idx, (grp_title, grp_depts, grp_aliases_str, grp_items) in enumerate(symptom_groups, start=1):
        aliases_list = [a.strip() for a in grp_aliases_str.split(",") if a.strip()]
        add(
            RagChunk(
                chunk_id=f"SEC-08-SYM-{idx:02d}",
                section_id=s8,
                section_title=s8_title,
                category="Symptom Routing Guide",
                topic=grp_title,
                question=f"Which department at Nepal Mediciti should I visit for {grp_title.lower()}?",
                aliases=aliases_list,
                answer=(
                    f"At {hospital_name}, patients experiencing {grp_title.lower()} are commonly seen by {grp_depts}. "
                    "Please note that this list is only for helping you find the right clinic—not a medical diagnosis. "
                    f"If symptoms are sudden, severe, or life-threatening (such as severe chest pain, sudden weakness, "
                    f"or trouble breathing), go to Emergency immediately or call {emergency}."
                ),
                key_facts=[
                    f"Recommended Department(s): {grp_depts}",
                    f"Covered Symptoms & Conditions ({len(grp_items)}): {', '.join(grp_items)}",
                ],
                source_url=f"{website}/doctor-mediciti/self-symptom-checker",
                live_data_note="Use the live booking API (/api/v1/triage/recommend) to match symptoms to currently active doctors and open OPD slots.",
            )
        )

    # Complete overview of all 37 departments
    dept_overview_lines = []
    for d in departments:
        official = d["name"]
        plain = DEPARTMENT_PLAIN_NAMES.get(official, (official, []))[0]
        dept_overview_lines.append(f"{official} ({plain})" if plain != official else official)

    add(
        RagChunk(
            chunk_id="SEC-08-DEPT-00",
            section_id=s8,
            section_title=s8_title,
            category="Departments Directory",
            topic="Complete List of All Clinical Departments",
            question="What medical departments and specialties are available at Nepal Mediciti Hospital?",
            aliases=[
                "all departments at mediciti",
                "list of clinics and centers of excellence",
                "specialties available in mediciti",
            ],
            answer=(
                f"{hospital_name} has {len(departments)} Centers of Excellence and specialty departments covering "
                "everything from routine family medicine and pediatrics to complex heart, brain, liver, kidney, and "
                "cancer care."
            ),
            key_facts=dept_overview_lines,
            source_url=f"{website}/CenterOfExcellence",
            live_data_note="Check the live hospital database/API for active doctors, consultation fees, and open OPD slots in each department.",
        )
    )

    # Group doctors by normalized department for counts & roster chunks
    official_dept_set = {d["name"] for d in departments}
    docs_by_dept: dict[str, list[dict[str, Any]]] = {d["name"]: [] for d in departments}
    for doc in doctors:
        norm_d = _normalize_doctor_department(doc.get("department", ""), official_dept_set)
        docs_by_dept.setdefault(norm_d, []).append(doc)

    for idx, dept in enumerate(departments, start=1):
        d_name = dept["name"]
        plain_label, keywords = DEPARTMENT_PLAIN_NAMES.get(d_name, (d_name, [d_name.lower()]))
        d_desc = _clean_sentence_end(dept.get("description", f"Department of {d_name} at {hospital_name}."))
        services = [_sanitize_text(s) for s in dept.get("services_offered", []) if _sanitize_text(s)]
        dept_docs = docs_by_dept.get(d_name, [])

        q_text = (
            f"What does the {d_name} ({plain_label}) department at Nepal Mediciti treat and what services does it offer?"
            if plain_label != d_name
            else f"What does the {d_name} department at Nepal Mediciti treat and what services does it offer?"
        )
        facts: list[str] = []
        if services:
            facts.append(f"Key Services & Treatments ({len(services)} listed): " + "; ".join(services[:15]))
            if len(services) > 15:
                facts.append("Additional Services: " + "; ".join(services[15:]))
        if dept_docs:
            facts.append(f"Published Specialists in Directory: {len(dept_docs)} doctor(s) (see Section 9 for full list)")

        add(
            RagChunk(
                chunk_id=f"SEC-08-DEPT-{idx:02d}",
                section_id=s8,
                section_title=s8_title,
                category="Clinical Department",
                topic=f"{d_name} — {plain_label}" if plain_label != d_name else d_name,
                question=q_text,
                aliases=keywords,
                answer=d_desc,
                key_facts=facts,
                source_url=dept.get("url", f"{website}/CenterOfExcellence"),
                live_data_note=f"Query the live booking database/API for current OPD availability and consultation fees in {d_name}.",
            )
        )

    # ------------------------------------------------------------------
    # SEC-09: Doctors & Specialists Directory
    # ------------------------------------------------------------------
    s9 = "SEC-09"
    s9_title = f"Doctors & Specialists Directory ({len(doctors)} Specialists)"

    roster_idx = 0
    for dept_name, dept_docs in docs_by_dept.items():
        if not dept_docs:
            continue
        roster_idx += 1
        plain_label, keywords = DEPARTMENT_PLAIN_NAMES.get(dept_name, (dept_name, [dept_name.lower()]))
        doc_lines = []
        for doc in dept_docs:
            focus = ", ".join(doc.get("area_of_focus", [])[:3]) or dept_name
            doc_lines.append(f"{doc['name']} — {doc.get('designation', 'Consultant')} (Focus: {focus})")
        add(
            RagChunk(
                chunk_id=f"SEC-09-ROSTER-{roster_idx:02d}",
                section_id=s9,
                section_title=s9_title,
                category="Department Specialist Roster",
                topic=f"Doctors in {dept_name} ({plain_label})",
                question=f"Which doctors work in the {dept_name} ({plain_label}) department at Nepal Mediciti?",
                aliases=[f"{dept_name} doctors", f"{plain_label} doctors", *keywords[:3]],
                answer=(
                    f"{hospital_name} lists {len(dept_docs)} specialist(s) in {dept_name} ({plain_label}). "
                    "You can view each doctor's full qualifications and background in the individual profiles below."
                ),
                key_facts=doc_lines,
                source_url=f"{website}/doctor-mediciti",
                live_data_note="Check the live booking database/API for today's available slots and consultation fees.",
            )
        )

    for idx, doc in enumerate(doctors, start=1):
        name = _sanitize_text(doc.get("name", ""))
        designation = _sanitize_text(doc.get("designation", "Consultant"))
        raw_dept = doc.get("department", "General Medicine")
        norm_dept = _normalize_doctor_department(raw_dept, official_dept_set)
        plain_dept = DEPARTMENT_PLAIN_NAMES.get(norm_dept, (norm_dept, []))[0]

        quals_str = _format_qualifications(doc.get("qualifications", []))
        focus_items = [_sanitize_text(f) for f in doc.get("area_of_focus", []) if _sanitize_text(f)]
        focus_str = ", ".join(focus_items) or norm_dept
        interests = [_sanitize_text(c) for c in doc.get("clinical_interests", []) if _sanitize_text(c)]
        langs_str = _format_languages(doc.get("languages", []))
        bio = _clean_sentence_end(doc.get("biography", ""))

        ans_parts = [
            f"{name} is a {designation} in the Department of {norm_dept} ({plain_dept}) at {hospital_name}.",
            f"Qualifications: {quals_str}.",
            f"Main areas of focus: {focus_str}.",
        ]
        if bio:
            ans_parts.append(bio)

        facts = [
            f"Department: {norm_dept} ({plain_dept})",
            f"Designation: {designation}",
            f"Qualifications: {quals_str}",
        ]
        if interests:
            facts.append(f"Special Clinical Interests: {', '.join(interests)}")
        if langs_str:
            facts.append(f"Languages Spoken: {langs_str}")

        doc_aliases = [name, f"{name} department", f"{norm_dept} {name}"]
        if focus_items:
            doc_aliases.append(focus_items[0])

        add(
            RagChunk(
                chunk_id=f"SEC-09-DOC-{idx:03d}",
                section_id=s9,
                section_title=s9_title,
                category="Doctor Profile",
                topic=f"{name} — {norm_dept}",
                question=f"Who is {name} at Nepal Mediciti, what do they treat, and what are their qualifications?",
                aliases=doc_aliases,
                answer=" ".join(ans_parts),
                key_facts=facts,
                source_url=doc.get("profile_url", f"{website}/doctor-mediciti"),
                live_data_note="Live OPD days, appointment time slots, and consultation fee in NPR are queried from the hospital database/API.",
            )
        )

    # ------------------------------------------------------------------
    # SEC-10: Medical Procedures, Treatments & Diagnostic Technologies
    # ------------------------------------------------------------------
    s10 = "SEC-10"
    s10_title = "Medical Procedures, Treatments & Diagnostic Technologies"

    # Extract full procedure descriptions scraped from /procedures page
    proc_page = _find_info_page(info_pages, "/procedures")
    proc_page_paras = _clean_paragraphs(proc_page, skip_short=15)
    proc_descriptions: dict[str, str] = {}
    for p_idx in range(len(proc_page_paras) - 1):
        cand_name = proc_page_paras[p_idx]
        cand_desc = proc_page_paras[p_idx + 1]
        if len(cand_name) < 75 and len(cand_desc) > len(cand_name) and not cand_name.endswith("."):
            proc_descriptions[cand_name.lower()] = cand_desc

    all_procs = [_sanitize_text(p["name"]) for p in catalogs.get("procedures", []) if _sanitize_text(p.get("name"))]
    all_treats = [_sanitize_text(t["name"]) for t in catalogs.get("treatments", []) if _sanitize_text(t.get("name")) and t["name"].lower() != "treatment"]
    all_techs = [_sanitize_text(t["name"]) for t in catalogs.get("technologies", []) if _sanitize_text(t.get("name"))]

    proc_themes: list[tuple[str, str, list[str], tuple[str, ...]]] = [
        (
            "Scans, Lab Biopsies & Advanced Diagnostic Machines",
            "What imaging machines, scans, and diagnostic technologies does Nepal Mediciti have?",
            ["MRI CT scan", "X-ray ultrasound", "mammography", "biopsy", "EEG EMG", "bronchoscopy"],
            ("mri", "ct scan", "computed tomography", "ultrasound", "x ray", "x-ray", "fluroscop", "fluoroscop", "mammography", "iopar", "opg", "eeg", "emg", "electroencephalography", "electromyography", "interventional radiology", "imaging guided", "bone marrow", "allergy skin", "bronchoscopy", "biofeedback"),
        ),
        (
            "Heart, Chest & Life-Support Procedures & Equipment",
            "What heart procedures and ICU life-support technologies are available at Nepal Mediciti?",
            ["angiogram", "ECMO", "ventilator", "stroke clot treatment", "RRT dialysis"],
            ("angiogram", "ecmo", "extra corporeal", "ventilator", "renal replacement", "rrt", "thrombolysis", "thrombectomy", "anaesthesia", "anesthesia", "nerve blocks"),
        ),
        (
            "Ear, Nose, Throat (ENT), Snoring & Voice Procedures",
            "What ENT, ear, sinus, tonsil, voice, and snoring surgeries are performed at Nepal Mediciti?",
            ["tonsillectomy", "sinus surgery FESS", "cochlear implant", "ear drum repair", "snoring surgery", "hearing test"],
            ("ear", "tonsil", "adenoid", "sinus", "fess", "nasal", "septal", "septoplasty", "mastoid", "myringoplasty", "tympanoplasty", "ossiculoplasty", "cochlear", "audiology", "audiogram", "otacoustic", "pinna", "snoring", "vocal", "tracheo", "grommet", "botox treatment for voice", "skull base"),
        ),
        (
            "Stomach, Liver, Endoscopy & Colon Procedures",
            "What stomach, liver, endoscopy, colonoscopy, and colorectal surgeries are offered at Nepal Mediciti?",
            ["endoscopy", "colonoscopy", "ERCP", "EUS", "laparoscopic colon surgery", "ascitic tapping"],
            ("endoscop", "colonoscopy", "ercp", "eus", "ugi", "oesophagosc", "paracentesis", "colon", "rectal", "transanal"),
        ),
        (
            "Breast Health, Cancer Treatments & Radiation Therapies",
            "What breast surgeries, cancer treatments, chemotherapy, and radiation options are offered at Nepal Mediciti?",
            ["chemotherapy", "radiation therapy", "immunotherapy", "targeted therapy", "breast surgery", "lumpectomy", "mastectomy"],
            ("breast", "lumpectomy", "mastectomy", "oncoplasty", "axillary", "sentinel lymph", "chemo", "radiation", "hormone", "hormonal", "immunotherapy", "targeted therapy", "picc line"),
        ),
        (
            "Bone, Joint, Spine, Rehab & Physiotherapy Techniques",
            "What orthopedic surgeries, pain techniques, and rehabilitation therapies are available at Nepal Mediciti?",
            ["knee replacement", "hip replacement", "arthroscopy", "physiotherapy techniques", "shock wave therapy", "TMS"],
            ("knee", "hip", "arthroscopic", "chiropractic", "activator", "active release", "flexion distraction", "graston", "neural mobilization", "pin and stretch", "post isometric", "thompson", "shock wave", "treadmill", "balance", "therapeutic exercise", "laser therapy", "lymphatic drainage", "tms", "transcranial", "dbs", "deep brain"),
        ),
        (
            "Eye, Dental & Plastic / Cosmetic Procedures",
            "What eye surgeries, dental treatments, and cosmetic/plastic procedures are offered at Nepal Mediciti?",
            ["cataract surgery", "root canal", "botox", "rhinoplasty", "gynecomastia", "PRP"],
            ("cataract", "phacoemulsification", "root canal", "rct", "botox injection", "rhinoplasty", "gynecomastia", "prp", "revision surgery"),
        ),
    ]

    used_procs: set[str] = set()
    used_treats: set[str] = set()
    used_techs: set[str] = set()

    for idx, (topic, question, aliases, kws) in enumerate(proc_themes, start=1):
        matched_procs = [p for p in all_procs if any(kw in p.lower() for kw in kws)]
        matched_treats = [t for t in all_treats if any(kw in t.lower() for kw in kws)]
        matched_techs = [t for t in all_techs if any(kw in t.lower() for kw in kws)]
        used_procs.update(matched_procs)
        used_treats.update(matched_treats)
        used_techs.update(matched_techs)

        facts: list[str] = []
        if matched_procs:
            facts.append(f"Procedures ({len(matched_procs)}): {', '.join(matched_procs)}")
        if matched_treats:
            facts.append(f"Treatments & Therapies ({len(matched_treats)}): {', '.join(matched_treats)}")
        if matched_techs:
            facts.append(f"Medical Technologies & Equipment ({len(matched_techs)}): {', '.join(matched_techs)}")

        # Include up to 3 plain descriptions from /procedures page if matched
        desc_snippets = []
        for mp in matched_procs:
            d = proc_descriptions.get(mp.lower())
            if d and not d.endswith(("...", "…")):
                desc_snippets.append(d)
        snippet_text = " ".join(desc_snippets[:2])

        add(
            RagChunk(
                chunk_id=f"SEC-10-{idx:02d}",
                section_id=s10,
                section_title=s10_title,
                category="Procedures & Technologies",
                topic=topic,
                question=question,
                aliases=aliases,
                answer=(
                    f"{hospital_name} offers specialized procedures, therapies, and diagnostic technologies for "
                    f"{topic.lower()}. " + (snippet_text if snippet_text else "")
                ),
                key_facts=facts,
                source_url=f"{website}/procedures",
            )
        )

    # Catch-all chunk so not a single procedure, treatment, or technology is ever omitted
    rem_procs = [p for p in all_procs if p not in used_procs]
    rem_treats = [t for t in all_treats if t not in used_treats]
    rem_techs = [t for t in all_techs if t not in used_techs]
    if rem_procs or rem_treats or rem_techs:
        rem_facts: list[str] = []
        if rem_procs:
            rem_facts.append(f"Additional Procedures: {', '.join(rem_procs)}")
        if rem_treats:
            rem_facts.append(f"Additional Treatments & Counseling: {', '.join(rem_treats)}")
        if rem_techs:
            rem_facts.append(f"Additional Equipment: {', '.join(rem_techs)}")
        add(
            RagChunk(
                chunk_id=f"SEC-10-{len(proc_themes) + 1:02d}",
                section_id=s10,
                section_title=s10_title,
                category="Procedures & Technologies",
                topic="Additional Specialized Therapies, Counseling & Surgical Services",
                question="What additional therapies, counseling services, and procedures does Nepal Mediciti provide?",
                aliases=["counseling therapy", "pharmacotherapy", "relaxation therapy", "general surgery"],
                answer=(
                    f"In addition to organ-specific surgeries and imaging, {hospital_name} provides supportive counseling, "
                    "relaxation therapy, medication management (pharmacotherapy), and general surgical care."
                ),
                key_facts=rem_facts,
                source_url=f"{website}/procedures",
            )
        )

    doc_meta = {
        "document_id": "NMC-KB-RAG-001",
        "hospital_name": hospital_name,
        "location": location,
        "accreditation": info.get("accreditation", "Nepal's 1st NABH International Accredited Hospital"),
        "opd_hours": opd_hours,
        "reception_phone": reception,
        "emergency_hotline": emergency,
        "heli_rescue_phone": heli,
        "email": email,
        "website": website,
        "last_synced": synced_date,
        "total_chunks": len(chunks),
        "counts": {
            "departments": len(departments),
            "doctors": len(doctors),
            "health_packages": len(packages),
            "symptoms": len(catalogs.get("symptoms", [])),
            "procedures": len(all_procs),
            "treatments": len(all_treats),
            "technologies": len(all_techs),
        },
    }
    return doc_meta, chunks


def _build_styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "RagTitle",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=19,
            leading=23,
            textColor=PRIMARY_PURPLE,
            spaceAfter=4,
        ),
        "subtitle": ParagraphStyle(
            "RagSubtitle",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.8,
            leading=13.5,
            textColor=TEXT_MUTED,
            spaceAfter=10,
        ),
        "meta_line": ParagraphStyle(
            "RagMetaLine",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.2,
            leading=13,
            textColor=TEXT_DARK,
            spaceAfter=2,
        ),
        "toc_line": ParagraphStyle(
            "RagTocLine",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.2,
            leading=13,
            textColor=TEXT_DARK,
            leftIndent=6,
            spaceAfter=2,
        ),
        "section": ParagraphStyle(
            "RagSection",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=13,
            leading=17,
            textColor=PRIMARY_PURPLE,
            spaceBefore=12,
            spaceAfter=6,
            keepWithNext=True,
        ),
        "chunk_header": ParagraphStyle(
            "RagChunkHeader",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.3,
            leading=11,
            textColor=PRIMARY_PURPLE,
            backColor=LIGHT_BG,
            borderPadding=(3, 5, 3, 5),
            spaceBefore=6,
            spaceAfter=3,
            keepWithNext=True,
        ),
        "question": ParagraphStyle(
            "RagQuestion",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=10.2,
            leading=13.8,
            textColor=ACCENT_TEAL,
            spaceAfter=2,
            keepWithNext=True,
        ),
        "aliases": ParagraphStyle(
            "RagAliases",
            parent=base["Normal"],
            fontName="Helvetica-Oblique",
            fontSize=8.4,
            leading=11.5,
            textColor=TEXT_MUTED,
            spaceAfter=3,
            keepWithNext=True,
        ),
        "answer": ParagraphStyle(
            "RagAnswer",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.5,
            leading=13.5,
            textColor=TEXT_DARK,
            spaceAfter=4,
        ),
        "fact": ParagraphStyle(
            "RagFact",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.0,
            leading=12.5,
            textColor=TEXT_DARK,
            leftIndent=10,
            spaceAfter=2,
        ),
        "live_note": ParagraphStyle(
            "RagLiveNote",
            parent=base["Normal"],
            fontName="Helvetica-Oblique",
            fontSize=8.6,
            leading=11.8,
            textColor=ACCENT_TEAL,
            backColor=SOFT_TEAL_BG,
            borderPadding=(2, 4, 2, 4),
            spaceBefore=2,
            spaceAfter=3,
        ),
        "source": ParagraphStyle(
            "RagSource",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.0,
            leading=10.5,
            textColor=TEXT_MUTED,
            spaceAfter=4,
        ),
    }


def _draw_page_chrome(canvas: Any, doc: Any) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(TEXT_MUTED)
    canvas.drawString(
        18 * mm,
        A4[1] - 12 * mm,
        "Nepal Mediciti Hospital — RAG Knowledge Base (NMC-KB-RAG-001)",
    )
    canvas.line(18 * mm, A4[1] - 14 * mm, A4[0] - 18 * mm, A4[1] - 14 * mm)
    canvas.drawRightString(A4[0] - 18 * mm, 11 * mm, f"Page {doc.page}")
    canvas.drawString(
        18 * mm,
        11 * mm,
        "Evergreen Public Hospital Knowledge Base | Live Slots & Pricing: Hospital Database",
    )
    canvas.restoreState()


def _chunk_flowables(chunk: RagChunk, styles: dict[str, ParagraphStyle]) -> list[Any]:
    """Render a RagChunk in a single-column linear reading order for clean RAG parsing."""
    items: list[Any] = [
        Paragraph(
            f"[CHUNK {_esc(chunk.chunk_id)} | {_esc(chunk.category)} | {_esc(chunk.topic)}]",
            styles["chunk_header"],
        ),
        Paragraph(f"<b>Q:</b> {_esc(chunk.question)}", styles["question"]),
    ]
    if chunk.aliases:
        items.append(
            Paragraph(
                f"<b>Common Search Terms:</b> {_esc(', '.join(chunk.aliases))}",
                styles["aliases"],
            )
        )
    items.append(Paragraph(f"<b>A:</b> {_esc(chunk.answer)}", styles["answer"]))

    if chunk.key_facts:
        items.append(Paragraph("<b>Key Facts:</b>", styles["meta_line"]))
        for fact in chunk.key_facts:
            items.append(Paragraph(f"&bull; {_esc(fact)}", styles["fact"]))

    if chunk.live_data_note:
        items.append(
            Paragraph(f"<b>Live Data Note:</b> {_esc(chunk.live_data_note)}", styles["live_note"])
        )

    if chunk.source_url:
        items.append(Paragraph(f"Source: {_esc(chunk.source_url)}", styles["source"]))

    items.append(HRFlowable(width="100%", thickness=0.5, color=BORDER_GRAY, spaceBefore=2, spaceAfter=6))

    approx_len = (
        len(chunk.question)
        + len(chunk.answer)
        + sum(len(f) for f in chunk.key_facts)
    )
    # Only wrap compact chunks in KeepTogether so long biographies never overflow an A4 frame.
    if approx_len < 1300:
        return [KeepTogether(items)]
    return items


def render_rag_pdf(
    doc_meta: dict[str, Any],
    chunks: list[RagChunk],
    output_pdf_path: Path,
) -> Path:
    """Build a linear, chunk-delimited RAG PDF from structured RagChunk records."""
    output_pdf_path.parent.mkdir(parents=True, exist_ok=True)
    styles = _build_styles()
    story: list[Any] = []

    # Cover & Document Control (linear single-column paragraphs for clean text extraction)
    story.append(Paragraph("Nepal Mediciti Hospital — Public Knowledge Base (RAG)", styles["title"]))
    story.append(
        Paragraph(
            "Plain-language Question &amp; Answer reference built for Retrieval-Augmented Generation (RAG) "
            "and patient assistance chatbots. Every chunk is self-contained with everyday search terms, clear "
            "answers, and explicit boundaries between evergreen hospital information and live database records.",
            styles["subtitle"],
        )
    )

    story.append(Paragraph("Document Control &amp; Quick Reference", styles["section"]))
    meta_rows = [
        ("Document ID", doc_meta["document_id"]),
        ("Hospital Name", doc_meta["hospital_name"]),
        ("Location", doc_meta["location"]),
        ("Accreditation", doc_meta["accreditation"]),
        ("General OPD Hours", doc_meta["opd_hours"]),
        ("Reception / Appointments", doc_meta["reception_phone"]),
        ("24/7 Emergency Hotline", doc_meta["emergency_hotline"]),
        ("Heli-Ambulance Rescue", doc_meta["heli_rescue_phone"]),
        ("Email / Website", f"{doc_meta['email']} | {doc_meta['website']}"),
        ("Last Synced", doc_meta["last_synced"]),
        (
            "Coverage Summary",
            f"{doc_meta['total_chunks']} RAG chunks covering {doc_meta['counts']['departments']} departments, "
            f"{doc_meta['counts']['doctors']} doctors, {doc_meta['counts']['health_packages']} health packages, "
            f"{doc_meta['counts']['symptoms']} symptoms, {doc_meta['counts']['procedures']} procedures, "
            f"{doc_meta['counts']['treatments']} treatments, and {doc_meta['counts']['technologies']} technologies.",
        ),
        (
            "Static vs. Live Boundary",
            "This document holds evergreen hospital services, policies, departments, symptoms, checkup inclusions, and "
            "doctor profiles. Real-time doctor schedules, open appointment slots, NPR consultation fees, live health "
            "package pricing, and personal lab results are queried directly from the hospital database/API.",
        ),
    ]
    for label, val in meta_rows:
        story.append(Paragraph(f"<b>{_esc(label)}:</b> {_esc(val)}", styles["meta_line"]))
    story.append(Spacer(1, 8))

    # Section Map / Table of Contents
    section_order: list[tuple[str, str, int]] = []
    counts_by_sec: dict[str, int] = {}
    titles_by_sec: dict[str, str] = {}
    for ch in chunks:
        counts_by_sec[ch.section_id] = counts_by_sec.get(ch.section_id, 0) + 1
        titles_by_sec[ch.section_id] = ch.section_title
    for sec_id in titles_by_sec:
        section_order.append((sec_id, titles_by_sec[sec_id], counts_by_sec[sec_id]))

    story.append(Paragraph("Section Map (Document Architecture)", styles["section"]))
    for sec_id, sec_title, cnt in section_order:
        story.append(
            Paragraph(
                f"<b>{_esc(sec_id)}:</b> {_esc(sec_title)} ({cnt} chunks)",
                styles["toc_line"],
            )
        )

    # Render each section sequentially
    current_sec = ""
    for ch in chunks:
        if ch.section_id != current_sec:
            current_sec = ch.section_id
            if ch.section_id in ("SEC-01", "SEC-08", "SEC-09", "SEC-10"):
                story.append(PageBreak())
            story.append(
                Paragraph(f"{_esc(ch.section_id)}: {_esc(ch.section_title)}", styles["section"])
            )
        story.extend(_chunk_flowables(ch, styles))

    doc = SimpleDocTemplate(
        str(output_pdf_path),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=20 * mm,
        bottomMargin=18 * mm,
        title="Nepal Mediciti Hospital - RAG Knowledge Base",
        author="Hospital Data Generator",
    )
    doc.build(story, onFirstPage=_draw_page_chrome, onLaterPages=_draw_page_chrome)
    logger.info("Generated RAG Q&A PDF (%d chunks) at %s", len(chunks), output_pdf_path)
    return output_pdf_path


def generate_rag_qa_pdf(
    input_json_path: Path = DEFAULT_INPUT_JSON,
    output_pdf_path: Path = DEFAULT_OUTPUT_PDF,
) -> Path:
    """Build a structured, plain-language Q&A RAG PDF grounded in scraped Nepal Mediciti data."""
    if not input_json_path.is_file():
        raise FileNotFoundError(
            f"Scraped data file not found at {input_json_path}. Run hospital_data/scraper.py first."
        )

    data = json.loads(input_json_path.read_text(encoding="utf-8"))
    doc_meta, chunks = build_rag_chunks(data)
    return render_rag_pdf(doc_meta, chunks, output_pdf_path)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(
        description="Generate a RAG-architecture Q&A PDF from scraped Nepal Mediciti data."
    )
    parser.add_argument(
        "--input",
        default=str(DEFAULT_INPUT_JSON),
        help="Path to nepal_mediciti_data.json.",
    )
    parser.add_argument(
        "--output",
        default=str(DEFAULT_OUTPUT_PDF),
        help="Output PDF file path.",
    )
    args = parser.parse_args(argv)

    out_pdf = generate_rag_qa_pdf(
        input_json_path=Path(args.input),
        output_pdf_path=Path(args.output),
    )
    print(f"RAG Q&A PDF written to: {out_pdf}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
