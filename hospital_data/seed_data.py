"""Curated Nepal / Kathmandu Valley synthetic catalogs for Hospital OPD mock data."""

from __future__ import annotations

from typing import Any

DEPARTMENTS_CATALOG: list[dict[str, Any]] = [
    {
        "code": "DEPT-GM",
        "name": "General Medicine",
        "description": (
            "Primary outpatient medical care for acute febrile illnesses, chronic disease "
            "management, preventive checkups, and general adult health consultations."
        ),
        "fee_range_npr": (600, 900),
        "specializations": [
            "Internal Medicine",
            "General Practice & Metabolic Care",
            "Infectious & Febrile Medicine",
        ],
        "qualifications": [
            "MBBS, MD (Internal Medicine)",
            "MBBS, MDGP",
            "MBBS, MD (General Medicine)",
        ],
        "visit_reasons": [
            "Persistent fever and generalized body ache",
            "Routine blood sugar and blood pressure follow-up",
            "Persistent cough and seasonal fatigue",
            "General health screening and weakness",
            "Acidity, bloating, and mild abdominal discomfort",
        ],
        "diagnoses": [
            {"icd10": "J06.9", "name": "Acute upper respiratory infection", "severities": ["mild", "moderate"]},
            {"icd10": "R50.9", "name": "Acute viral febrile illness", "severities": ["mild", "moderate"]},
            {"icd10": "K21.9", "name": "Gastro-esophageal reflux disease", "severities": ["mild", "moderate"]},
            {"icd10": "E11.9", "name": "Type 2 diabetes mellitus follow-up", "severities": ["mild", "moderate"]},
            {"icd10": "I10", "name": "Essential hypertension follow-up", "severities": ["mild", "moderate"]},
        ],
        "medications": [
            {
                "name": "Paracetamol",
                "dosage": "500 mg",
                "frequency": "TID as needed",
                "duration_days": 5,
                "instructions": "Take after meals if fever or body ache persists.",
                "allergy_tag": "none",
            },
            {
                "name": "Pantoprazole",
                "dosage": "40 mg",
                "frequency": "Once daily",
                "duration_days": 14,
                "instructions": "Take 30 minutes before breakfast.",
                "allergy_tag": "none",
            },
            {
                "name": "Amoxicillin",
                "dosage": "500 mg",
                "frequency": "TID",
                "duration_days": 7,
                "instructions": "Complete full course after meals.",
                "allergy_tag": "penicillin",
            },
            {
                "name": "Azithromycin",
                "dosage": "500 mg",
                "frequency": "Once daily",
                "duration_days": 5,
                "instructions": "Take 1 hour before or 2 hours after food.",
                "allergy_tag": "none",
            },
            {
                "name": "Metformin",
                "dosage": "500 mg",
                "frequency": "BID",
                "duration_days": 30,
                "instructions": "Take with breakfast and dinner.",
                "allergy_tag": "none",
            },
        ],
        "lab_tests": [
            {
                "name": "Complete Blood Count (CBC)",
                "category": "Hematology",
                "fee_npr": 550,
                "normal_result": "WBC, RBC, Hb, and platelets within reference range.",
                "abnormal_result": "Mild leukocytosis noted; correlate clinically.",
            },
            {
                "name": "Fasting Blood Glucose & HbA1c",
                "category": "Biochemistry",
                "fee_npr": 1200,
                "normal_result": "Fasting glucose and HbA1c within target range.",
                "abnormal_result": "Mildly elevated fasting glucose; dietary review advised.",
            },
            {
                "name": "Comprehensive Metabolic Panel (LFT/RFT)",
                "category": "Biochemistry",
                "fee_npr": 1600,
                "normal_result": "Liver and renal parameters within reference limits.",
                "abnormal_result": "Borderline transaminase elevation noted.",
            },
        ],
    },
    {
        "code": "DEPT-CARD",
        "name": "Cardiology",
        "description": (
            "Outpatient cardiovascular clinic for hypertension, palpitations, chest pain "
            "evaluation, lipid disorders, and non-invasive cardiac follow-up."
        ),
        "fee_range_npr": (1000, 1500),
        "specializations": [
            "Clinical & Preventive Cardiology",
            "Non-Invasive Cardiology",
            "Hypertension & Heart Failure Care",
        ],
        "qualifications": [
            "MBBS, MD, DM (Cardiology)",
            "MBBS, MD (Internal Medicine), Fellowship in Cardiology",
        ],
        "visit_reasons": [
            "Intermittent chest discomfort on exertion",
            "Elevated blood pressure readings at home",
            "Occasional palpitations and lightheadedness",
            "Annual cardiac risk evaluation and lipid check",
            "Shortness of breath while climbing stairs",
        ],
        "diagnoses": [
            {"icd10": "I10", "name": "Essential (primary) hypertension", "severities": ["mild", "moderate"]},
            {"icd10": "R00.2", "name": "Benign palpitations under evaluation", "severities": ["mild", "moderate"]},
            {"icd10": "E78.5", "name": "Dyslipidemia", "severities": ["mild", "moderate"]},
            {"icd10": "R07.9", "name": "Atypical chest pain evaluation", "severities": ["mild", "moderate"]},
        ],
        "medications": [
            {
                "name": "Amlodipine",
                "dosage": "5 mg",
                "frequency": "Once daily",
                "duration_days": 30,
                "instructions": "Take every morning at the same time.",
                "allergy_tag": "none",
            },
            {
                "name": "Atorvastatin",
                "dosage": "10 mg",
                "frequency": "Once nightly",
                "duration_days": 30,
                "instructions": "Take after dinner.",
                "allergy_tag": "none",
            },
            {
                "name": "Losartan",
                "dosage": "50 mg",
                "frequency": "Once daily",
                "duration_days": 30,
                "instructions": "Monitor blood pressure twice weekly.",
                "allergy_tag": "none",
            },
            {
                "name": "Low-Dose Aspirin",
                "dosage": "75 mg",
                "frequency": "Once daily",
                "duration_days": 30,
                "instructions": "Take after lunch.",
                "allergy_tag": "aspirin",
            },
        ],
        "lab_tests": [
            {
                "name": "12-Lead Electrocardiogram (ECG)",
                "category": "Cardiac Diagnostics",
                "fee_npr": 500,
                "normal_result": "Normal sinus rhythm; no acute ST-T changes.",
                "abnormal_result": "Mild sinus tachycardia; non-specific ST-T changes.",
            },
            {
                "name": "Fasting Lipid Profile",
                "category": "Biochemistry",
                "fee_npr": 950,
                "normal_result": "Total cholesterol and LDL within acceptable range.",
                "abnormal_result": "Borderline high LDL cholesterol.",
            },
            {
                "name": "Transthoracic Echocardiogram",
                "category": "Cardiac Imaging",
                "fee_npr": 2800,
                "normal_result": "Preserved LV systolic function (LVEF 60%).",
                "abnormal_result": "Grade I diastolic relaxation abnormality.",
            },
        ],
    },
    {
        "code": "DEPT-ORTHO",
        "name": "Orthopedics",
        "description": (
            "Musculoskeletal outpatient department managing joint pain, spine stiffness, "
            "sports sprains, osteoarthritis, and post-fracture rehabilitation."
        ),
        "fee_range_npr": (800, 1200),
        "specializations": [
            "Joint Replacement & Arthroscopy",
            "Spine & Musculoskeletal Medicine",
            "Trauma & Sports Orthopedics",
        ],
        "qualifications": [
            "MBBS, MS (Orthopedics)",
            "MBBS, MS (Ortho), Fellowship in Spine & Joint Care",
        ],
        "visit_reasons": [
            "Chronic knee pain and morning stiffness",
            "Lower back pain radiating to hip",
            "Ankle sprain after stepping on uneven pavement",
            "Shoulder pain restricting overhead movement",
            "Follow-up after minor wrist injury",
        ],
        "diagnoses": [
            {"icd10": "M17.9", "name": "Osteoarthritis of knee", "severities": ["mild", "moderate"]},
            {"icd10": "M54.5", "name": "Mechanical low back pain", "severities": ["mild", "moderate"]},
            {"icd10": "S93.4", "name": "Ankle ligament sprain", "severities": ["mild", "moderate"]},
            {"icd10": "M75.1", "name": "Rotator cuff tendinitis", "severities": ["mild", "moderate"]},
        ],
        "medications": [
            {
                "name": "Aceclofenac",
                "dosage": "100 mg",
                "frequency": "BID",
                "duration_days": 7,
                "instructions": "Take strictly after meals.",
                "allergy_tag": "aspirin",
            },
            {
                "name": "Paracetamol + Tramadol",
                "dosage": "325/37.5 mg",
                "frequency": "BID as needed",
                "duration_days": 5,
                "instructions": "Take after food for severe joint discomfort.",
                "allergy_tag": "none",
            },
            {
                "name": "Calcium + Vitamin D3",
                "dosage": "500 mg / 400 IU",
                "frequency": "Once daily",
                "duration_days": 30,
                "instructions": "Take after lunch.",
                "allergy_tag": "none",
            },
            {
                "name": "Diclofenac Topical Gel",
                "dosage": "1% w/w",
                "frequency": "TID topical",
                "duration_days": 14,
                "instructions": "Apply gently over affected joint.",
                "allergy_tag": "aspirin",
            },
        ],
        "lab_tests": [
            {
                "name": "Digital X-Ray (AP/Lateral)",
                "category": "Radiology",
                "fee_npr": 900,
                "normal_result": "No acute fracture or dislocation seen.",
                "abnormal_result": "Mild joint space narrowing consistent with degenerative changes.",
            },
            {
                "name": "Serum Vitamin D & Uric Acid",
                "category": "Biochemistry",
                "fee_npr": 1500,
                "normal_result": "Serum uric acid and Vitamin D within normal limits.",
                "abnormal_result": "Insufficient Vitamin D level noted.",
            },
        ],
    },
    {
        "code": "DEPT-PED",
        "name": "Pediatrics",
        "description": (
            "Outpatient care for infants, children, and adolescents covering acute "
            "pediatric infections, growth monitoring, nutrition, and immunization."
        ),
        "fee_range_npr": (700, 1000),
        "specializations": [
            "General Pediatrics & Adolescent Health",
            "Pediatric Respiratory & Allergy Care",
            "Growth & Immunization Clinic",
        ],
        "qualifications": [
            "MBBS, MD (Pediatrics)",
            "MBBS, DCH, MD (Pediatrics)",
        ],
        "visit_reasons": [
            "Childhood fever, cough, and reduced appetite",
            "Scheduled pediatric growth and immunization review",
            "Recurring wheezing during cold mornings",
            "Mild abdominal cramps and loose stools",
            "School health checkup and nutrition guidance",
        ],
        "diagnoses": [
            {"icd10": "J00", "name": "Acute nasopharyngitis (common cold)", "severities": ["mild"]},
            {"icd10": "J45.9", "name": "Mild intermittent childhood asthma", "severities": ["mild", "moderate"]},
            {"icd10": "A09", "name": "Acute viral gastroenteritis", "severities": ["mild", "moderate"]},
            {"icd10": "Z00.1", "name": "Routine child health examination", "severities": ["mild"]},
        ],
        "medications": [
            {
                "name": "Paracetamol Pediatric Syrup",
                "dosage": "250 mg/5 mL",
                "frequency": "TID as needed",
                "duration_days": 5,
                "instructions": "Weight-adjusted dose after meals if febrile.",
                "allergy_tag": "none",
            },
            {
                "name": "Oral Rehydration Salts (ORS)",
                "dosage": "1 sachet",
                "frequency": "After each loose stool",
                "duration_days": 5,
                "instructions": "Dissolve in 1 liter of clean boiled/cooled water.",
                "allergy_tag": "none",
            },
            {
                "name": "Salbutamol Nebulizer / MDI",
                "dosage": "100 mcg",
                "frequency": "PRN with spacer",
                "duration_days": 14,
                "instructions": "Use with spacer device during wheezing episodes.",
                "allergy_tag": "none",
            },
            {
                "name": "Cefixime Suspension",
                "dosage": "100 mg/5 mL",
                "frequency": "BID",
                "duration_days": 5,
                "instructions": "Shake bottle well before each dose.",
                "allergy_tag": "none",
            },
        ],
        "lab_tests": [
            {
                "name": "Pediatric Complete Blood Count (CBC)",
                "category": "Hematology",
                "fee_npr": 550,
                "normal_result": "Age-appropriate hemoglobin and leukocyte count.",
                "abnormal_result": "Mild lymphocytosis consistent with viral etiology.",
            },
            {
                "name": "Stool Routine & Microscopy",
                "category": "Microbiology",
                "fee_npr": 350,
                "normal_result": "No ova, cysts, or parasites detected.",
                "abnormal_result": "Few pus cells seen; supportive hydration advised.",
            },
        ],
    },
    {
        "code": "DEPT-DERM",
        "name": "Dermatology",
        "description": (
            "Skin, hair, and nail outpatient clinic treating eczema, acne, fungal "
            "infections, urticaria, and allergic dermatoses."
        ),
        "fee_range_npr": (750, 1100),
        "specializations": [
            "Clinical Dermatology & Allergy",
            "Dermatopathology & Hair Disorders",
        ],
        "qualifications": [
            "MBBS, MD (Dermatology, Venereology & Leprology)",
            "MBBS, DDVL, MD (Dermatology)",
        ],
        "visit_reasons": [
            "Itchy red rash on forearms and neck",
            "Persistent facial acne flare-up",
            "Dry scaly patches worsening in winter",
            "Seasonal hives and skin itching",
            "Hair thinning and scalp flaking",
        ],
        "diagnoses": [
            {"icd10": "L20.9", "name": "Atopic dermatitis / eczema", "severities": ["mild", "moderate"]},
            {"icd10": "L70.0", "name": "Acne vulgaris", "severities": ["mild", "moderate"]},
            {"icd10": "L50.9", "name": "Allergic urticaria", "severities": ["mild", "moderate"]},
            {"icd10": "B35.4", "name": "Superficial dermatophytosis", "severities": ["mild", "moderate"]},
        ],
        "medications": [
            {
                "name": "Cetirizine",
                "dosage": "10 mg",
                "frequency": "Once nightly",
                "duration_days": 14,
                "instructions": "Take at bedtime; may cause mild drowsiness.",
                "allergy_tag": "none",
            },
            {
                "name": "Mometasone Furoate Cream",
                "dosage": "0.1%",
                "frequency": "Once daily topical",
                "duration_days": 10,
                "instructions": "Apply thin layer to affected area only.",
                "allergy_tag": "none",
            },
            {
                "name": "Adapalene Gel",
                "dosage": "0.1%",
                "frequency": "Once nightly topical",
                "duration_days": 30,
                "instructions": "Apply pea-sized amount on dry face at night; use sunscreen.",
                "allergy_tag": "none",
            },
            {
                "name": "Clotrimazole Cream",
                "dosage": "1%",
                "frequency": "BID topical",
                "duration_days": 21,
                "instructions": "Apply to clean dry skin for full 3 weeks.",
                "allergy_tag": "none",
            },
        ],
        "lab_tests": [
            {
                "name": "KOH Skin Scraping Microscopy",
                "category": "Microbiology",
                "fee_npr": 400,
                "normal_result": "No fungal hyphae or spores seen.",
                "abnormal_result": "Few septate fungal hyphae detected.",
            },
            {
                "name": "Serum IgE Total",
                "category": "Immunology",
                "fee_npr": 1100,
                "normal_result": "Total IgE within reference interval.",
                "abnormal_result": "Elevated IgE consistent with atopic predisposition.",
            },
        ],
    },
    {
        "code": "DEPT-GYN",
        "name": "Gynecology",
        "description": (
            "Women's health and obstetrics outpatient clinic providing prenatal care, "
            "menstrual disorder evaluation, PCOS management, and preventive screening."
        ),
        "fee_range_npr": (850, 1300),
        "specializations": [
            "Obstetrics & Gynecology",
            "Reproductive Endocrinology & PCOS Care",
            "Preventive Women's Health",
        ],
        "qualifications": [
            "MBBS, MD (Obstetrics & Gynecology)",
            "MBBS, MS (OBGYN)",
        ],
        "visit_reasons": [
            "Irregular menstrual cycles and fatigue",
            "Routine antenatal checkup",
            "Lower abdominal pelvic discomfort",
            "Preconception counseling and blood work",
            "Postnatal follow-up consultation",
        ],
        "diagnoses": [
            {"icd10": "N92.6", "name": "Irregular menstruation", "severities": ["mild", "moderate"]},
            {"icd10": "E28.2", "name": "Polycystic ovarian syndrome evaluation", "severities": ["mild", "moderate"]},
            {"icd10": "Z34.9", "name": "Routine antenatal supervision", "severities": ["mild"]},
            {"icd10": "D50.9", "name": "Iron deficiency anemia screening", "severities": ["mild", "moderate"]},
        ],
        "medications": [
            {
                "name": "Ferrous Sulfate + Folic Acid",
                "dosage": "200 mg / 0.4 mg",
                "frequency": "Once daily",
                "duration_days": 30,
                "instructions": "Take after lunch with vitamin C rich beverage.",
                "allergy_tag": "none",
            },
            {
                "name": "Folic Acid",
                "dosage": "5 mg",
                "frequency": "Once daily",
                "duration_days": 30,
                "instructions": "Take after breakfast.",
                "allergy_tag": "none",
            },
            {
                "name": "Mefenamic Acid",
                "dosage": "500 mg",
                "frequency": "TID as needed",
                "duration_days": 4,
                "instructions": "Take after food for menstrual cramps.",
                "allergy_tag": "aspirin",
            },
            {
                "name": "Nitrofurantoin",
                "dosage": "100 mg",
                "frequency": "BID",
                "duration_days": 5,
                "instructions": "Take with food and maintain adequate hydration.",
                "allergy_tag": "none",
            },
        ],
        "lab_tests": [
            {
                "name": "Pelvic Ultrasound (USG)",
                "category": "Radiology",
                "fee_npr": 1400,
                "normal_result": "Normal uterus and bilateral adnexa.",
                "abnormal_result": "Mildly enlarged ovaries with peripheral follicles.",
            },
            {
                "name": "Thyroid Profile (TSH, Free T4) & Hemoglobin",
                "category": "Biochemistry",
                "fee_npr": 1350,
                "normal_result": "Euthyroid status and adequate hemoglobin.",
                "abnormal_result": "Mildly elevated TSH; borderline low hemoglobin.",
            },
        ],
    },
    {
        "code": "DEPT-ENT",
        "name": "ENT",
        "description": (
            "Otorhinolaryngology outpatient service for ear infections, sinusitis, "
            "tonsillitis, allergic rhinitis, tinnitus, and voice disorders."
        ),
        "fee_range_npr": (700, 1100),
        "specializations": [
            "Ear, Nose & Throat Surgery",
            "Rhinology & Sinus Care",
            "Otology & Audiology",
        ],
        "qualifications": [
            "MBBS, MS (ENT & Head-Neck Surgery)",
            "MBBS, DLO, MS (ENT)",
        ],
        "visit_reasons": [
            "Persistent sore throat and painful swallowing",
            "Nasal blockage and facial sinus pressure",
            "Right earache and muffled hearing",
            "Morning sneezing and watery nasal discharge",
            "Hoarseness of voice for ten days",
        ],
        "diagnoses": [
            {"icd10": "J03.9", "name": "Acute tonsillitis", "severities": ["mild", "moderate"]},
            {"icd10": "J01.9", "name": "Acute maxillary sinusitis", "severities": ["mild", "moderate"]},
            {"icd10": "J30.4", "name": "Allergic rhinitis", "severities": ["mild", "moderate"]},
            {"icd10": "H60.9", "name": "Otitis externa / wax impaction", "severities": ["mild"]},
        ],
        "medications": [
            {
                "name": "Fluticasone Nasal Spray",
                "dosage": "50 mcg/spray",
                "frequency": "2 sprays each nostril OD",
                "duration_days": 21,
                "instructions": "Prime spray and direct slightly away from nasal septum.",
                "allergy_tag": "none",
            },
            {
                "name": "Fexofenadine",
                "dosage": "120 mg",
                "frequency": "Once daily",
                "duration_days": 14,
                "instructions": "Take with water; avoid fruit juice immediately after.",
                "allergy_tag": "none",
            },
            {
                "name": "Saline Nasal Rinse",
                "dosage": "0.9% isotonic",
                "frequency": "BID",
                "duration_days": 14,
                "instructions": "Use morning and evening for sinus hygiene.",
                "allergy_tag": "none",
            },
            {
                "name": "Amoxicillin-Clavulanate",
                "dosage": "625 mg",
                "frequency": "BID",
                "duration_days": 7,
                "instructions": "Take at start of meal to minimize GI upset.",
                "allergy_tag": "penicillin",
            },
        ],
        "lab_tests": [
            {
                "name": "Pure Tone Audiometry (PTA)",
                "category": "Audiology",
                "fee_npr": 1000,
                "normal_result": "Bilateral hearing thresholds within normal limits.",
                "abnormal_result": "Mild unilateral conductive hearing loss.",
            },
            {
                "name": "Diagnostic Nasal Endoscopy",
                "category": "ENT Diagnostics",
                "fee_npr": 1500,
                "normal_result": "Patent nasal passages without polyps or purulence.",
                "abnormal_result": "Turbinate hypertrophy with mucoid discharge.",
            },
        ],
    },
    {
        "code": "DEPT-NEURO",
        "name": "Neurology",
        "description": (
            "Outpatient neurological consultations for migraine, chronic headaches, "
            "vertigo, peripheral neuropathy, and seizure disorder follow-up."
        ),
        "fee_range_npr": (1100, 1600),
        "specializations": [
            "Headache & Migraine Clinic",
            "Clinical Neurology & Stroke Prevention",
            "Neuropathy & Movement Disorders",
        ],
        "qualifications": [
            "MBBS, MD, DM (Neurology)",
            "MBBS, MD (Internal Medicine), Fellowship in Neurology",
        ],
        "visit_reasons": [
            "Recurrent throbbing one-sided headaches with nausea",
            "Episodic spinning dizziness on changing posture",
            "Tingling and numbness in feet",
            "Chronic tension-type headache and poor sleep",
            "Routine follow-up for migraine prophylaxis",
        ],
        "diagnoses": [
            {"icd10": "G43.9", "name": "Migraine without aura", "severities": ["mild", "moderate"]},
            {"icd10": "G44.2", "name": "Tension-type headache", "severities": ["mild", "moderate"]},
            {"icd10": "H81.1", "name": "Benign paroxysmal positional vertigo", "severities": ["mild", "moderate"]},
            {"icd10": "G62.9", "name": "Peripheral neuropathy evaluation", "severities": ["mild", "moderate"]},
        ],
        "medications": [
            {
                "name": "Sumatriptan",
                "dosage": "50 mg",
                "frequency": "At headache onset (PRN)",
                "duration_days": 15,
                "instructions": "Take at early sign of migraine; max 2 doses in 24h.",
                "allergy_tag": "sulfa",
            },
            {
                "name": "Propranolol",
                "dosage": "40 mg",
                "frequency": "Once daily",
                "duration_days": 30,
                "instructions": "Take daily for migraine prevention; do not stop abruptly.",
                "allergy_tag": "none",
            },
            {
                "name": "Betahistine",
                "dosage": "16 mg",
                "frequency": "TID",
                "duration_days": 14,
                "instructions": "Take after meals for vertigo episodes.",
                "allergy_tag": "none",
            },
            {
                "name": "Methylcobalamin",
                "dosage": "1500 mcg",
                "frequency": "Once daily",
                "duration_days": 30,
                "instructions": "Take after breakfast.",
                "allergy_tag": "none",
            },
        ],
        "lab_tests": [
            {
                "name": "Serum Vitamin B12 & Folate",
                "category": "Biochemistry",
                "fee_npr": 1400,
                "normal_result": "Vitamin B12 and folate within normal reference range.",
                "abnormal_result": "Borderline low Vitamin B12 noted.",
            },
            {
                "name": "Brain MRI Screening",
                "category": "Neuroimaging",
                "fee_npr": 6500,
                "normal_result": "No acute intracranial abnormality or mass lesion.",
                "abnormal_result": "Few non-specific mild white matter hyperintensities.",
            },
        ],
    },
]


SYMPTOM_DEPARTMENT_MAPPINGS: list[dict[str, Any]] = [
    # General Medicine
    {"keyword": "fever", "department": "General Medicine", "weight": 10, "notes": "Primary triage for acute fever"},
    {"keyword": "body ache", "department": "General Medicine", "weight": 8, "notes": "Viral/systemic symptoms"},
    {"keyword": "fatigue", "department": "General Medicine", "weight": 7, "notes": "General weakness workup"},
    {"keyword": "diabetes checkup", "department": "General Medicine", "weight": 9, "notes": "Routine glycemic review"},
    {"keyword": "acidity", "department": "General Medicine", "weight": 8, "notes": "GERD / dyspepsia"},
    {"keyword": "general checkup", "department": "General Medicine", "weight": 9, "notes": "Preventive OPD visit"},
    # Cardiology
    {"keyword": "chest pain", "department": "Cardiology", "weight": 10, "notes": "Cardiovascular evaluation"},
    {"keyword": "palpitations", "department": "Cardiology", "weight": 10, "notes": "Heart rhythm check"},
    {"keyword": "high blood pressure", "department": "Cardiology", "weight": 9, "notes": "Hypertension management"},
    {"keyword": "shortness of breath", "department": "Cardiology", "weight": 8, "notes": "Exertional dyspnea review"},
    {"keyword": "cholesterol", "department": "Cardiology", "weight": 7, "notes": "Lipid & cardiac risk"},
    # Orthopedics
    {"keyword": "joint pain", "department": "Orthopedics", "weight": 10, "notes": "Arthritis / joint clinic"},
    {"keyword": "knee pain", "department": "Orthopedics", "weight": 10, "notes": "Knee osteoarthritis / sprain"},
    {"keyword": "back pain", "department": "Orthopedics", "weight": 9, "notes": "Spine & lumbar evaluation"},
    {"keyword": "ankle sprain", "department": "Orthopedics", "weight": 9, "notes": "Acute musculoskeletal injury"},
    {"keyword": "shoulder stiffness", "department": "Orthopedics", "weight": 8, "notes": "Rotator cuff / mobility"},
    # Pediatrics
    {"keyword": "child fever", "department": "Pediatrics", "weight": 10, "notes": "Pediatric febrile care"},
    {"keyword": "pediatric cough", "department": "Pediatrics", "weight": 9, "notes": "Childhood respiratory care"},
    {"keyword": "child vaccination", "department": "Pediatrics", "weight": 10, "notes": "Immunization clinic"},
    {"keyword": "child wheezing", "department": "Pediatrics", "weight": 9, "notes": "Pediatric airway assessment"},
    {"keyword": "child stomach ache", "department": "Pediatrics", "weight": 8, "notes": "Pediatric GI care"},
    # Dermatology
    {"keyword": "skin rash", "department": "Dermatology", "weight": 10, "notes": "Dermatological evaluation"},
    {"keyword": "itching", "department": "Dermatology", "weight": 9, "notes": "Pruritus / urticaria"},
    {"keyword": "acne", "department": "Dermatology", "weight": 10, "notes": "Acne clinic"},
    {"keyword": "eczema", "department": "Dermatology", "weight": 10, "notes": "Atopic skin care"},
    {"keyword": "hair fall", "department": "Dermatology", "weight": 8, "notes": "Scalp & hair clinic"},
    # Gynecology
    {"keyword": "irregular periods", "department": "Gynecology", "weight": 10, "notes": "Menstrual cycle evaluation"},
    {"keyword": "prenatal checkup", "department": "Gynecology", "weight": 10, "notes": "Antenatal clinic"},
    {"keyword": "pelvic pain", "department": "Gynecology", "weight": 9, "notes": "Gynecological review"},
    {"keyword": "pcos", "department": "Gynecology", "weight": 10, "notes": "Hormonal & reproductive care"},
    {"keyword": "pregnancy follow-up", "department": "Gynecology", "weight": 10, "notes": "Obstetric supervision"},
    # ENT
    {"keyword": "sore throat", "department": "ENT", "weight": 10, "notes": "Tonsil / pharyngeal exam"},
    {"keyword": "ear pain", "department": "ENT", "weight": 10, "notes": "Otology evaluation"},
    {"keyword": "sinus congestion", "department": "ENT", "weight": 10, "notes": "Sinusitis / nasal exam"},
    {"keyword": "hearing loss", "department": "ENT", "weight": 9, "notes": "Audiology screening"},
    {"keyword": "hoarse voice", "department": "ENT", "weight": 8, "notes": "Laryngeal exam"},
    # Neurology
    {"keyword": "migraine", "department": "Neurology", "weight": 10, "notes": "Headache & migraine clinic"},
    {"keyword": "severe headache", "department": "Neurology", "weight": 9, "notes": "Neurological headache review"},
    {"keyword": "dizziness", "department": "Neurology", "weight": 9, "notes": "Vertigo & balance assessment"},
    {"keyword": "numbness", "department": "Neurology", "weight": 10, "notes": "Neuropathy workup"},
    {"keyword": "tingling in feet", "department": "Neurology", "weight": 9, "notes": "Peripheral nerve check"},
    # --- Nepali (Romanized + Devanagari) & Expanded Specialty Symptoms ---
    # General Medicine (Internal Medicine and Endocrinology)
    {"keyword": "jworo", "department": "General Medicine", "weight": 10, "notes": "Nepali: fever / febrile workup"},
    {"keyword": "jworo aauxa", "department": "General Medicine", "weight": 10, "notes": "Nepali: having fever"},
    {"keyword": "jyu dukhxa", "department": "General Medicine", "weight": 8, "notes": "Nepali: body ache"},
    {"keyword": "anga dukhxa", "department": "General Medicine", "weight": 8, "notes": "Nepali: generalized body ache"},
    {"keyword": "kamjori lagxa", "department": "General Medicine", "weight": 8, "notes": "Nepali: physical weakness"},
    {"keyword": "thakai lagxa", "department": "General Medicine", "weight": 8, "notes": "Nepali: fatigue / tiredness"},
    {"keyword": "jyu galxa", "department": "General Medicine", "weight": 8, "notes": "Nepali: malaise / lethargy"},
    {"keyword": "ruga khoki", "department": "General Medicine", "weight": 9, "notes": "Nepali: common cold and cough"},
    {"keyword": "banta hunxa", "department": "General Medicine", "weight": 9, "notes": "Nepali: vomiting"},
    {"keyword": "wakwak lagxa", "department": "General Medicine", "weight": 8, "notes": "Nepali: nausea"},
    {"keyword": "sugar checkup", "department": "General Medicine", "weight": 9, "notes": "Diabetes / glycemic checkup"},
    {"keyword": "thyroid checkup", "department": "General Medicine", "weight": 9, "notes": "Endocrinology / thyroid checkup"},
    {"keyword": "ज्वरो", "department": "General Medicine", "weight": 10, "notes": "Nepali Devanagari: fever"},
    {"keyword": "कमजोरी", "department": "General Medicine", "weight": 8, "notes": "Nepali Devanagari: weakness"},
    # Cardiology
    {"keyword": "chhati dukhxa", "department": "Cardiology", "weight": 10, "notes": "Nepali: chest pain"},
    {"keyword": "chhati bhari hunxa", "department": "Cardiology", "weight": 10, "notes": "Nepali: chest heaviness"},
    {"keyword": "chhati kasinxa", "department": "Cardiology", "weight": 10, "notes": "Nepali: chest tightness"},
    {"keyword": "mutu dukhxa", "department": "Cardiology", "weight": 10, "notes": "Nepali: heart / precordial pain"},
    {"keyword": "mutu dhukdhuk hunxa", "department": "Cardiology", "weight": 10, "notes": "Nepali: palpitations"},
    {"keyword": "mutu dhadkinxa", "department": "Cardiology", "weight": 10, "notes": "Nepali: racing heartbeat"},
    {"keyword": "blood pressure badhyo", "department": "Cardiology", "weight": 9, "notes": "Nepali: elevated blood pressure"},
    {"keyword": "bp badhyo", "department": "Cardiology", "weight": 9, "notes": "Nepali: high BP check"},
    {"keyword": "छाती दुख्छ", "department": "Cardiology", "weight": 10, "notes": "Nepali Devanagari: chest pain"},
    {"keyword": "मुटु ढुकढुक", "department": "Cardiology", "weight": 10, "notes": "Nepali Devanagari: palpitations"},
    # Orthopedics (Orthopaedic Surgery)
    {"keyword": "ghuda dukhxa", "department": "Orthopedics", "weight": 10, "notes": "Nepali: knee pain / joint clinic"},
    {"keyword": "ghuda sunniyo", "department": "Orthopedics", "weight": 10, "notes": "Nepali: knee swelling"},
    {"keyword": "jorni dukhxa", "department": "Orthopedics", "weight": 10, "notes": "Nepali: joint pain"},
    {"keyword": "goda dukhxa", "department": "Orthopedics", "weight": 9, "notes": "Nepali: leg / knee pain"},
    {"keyword": "kamar dukhxa", "department": "Orthopedics", "weight": 10, "notes": "Nepali: lower back pain"},
    {"keyword": "dhad dukhxa", "department": "Orthopedics", "weight": 10, "notes": "Nepali: spine / back pain"},
    {"keyword": "pithyu dukhxa", "department": "Orthopedics", "weight": 9, "notes": "Nepali: upper/mid back pain"},
    {"keyword": "kum dukhxa", "department": "Orthopedics", "weight": 9, "notes": "Nepali: shoulder pain"},
    {"keyword": "gardan dukhxa", "department": "Orthopedics", "weight": 9, "notes": "Nepali: neck pain / cervical"},
    {"keyword": "khutta markiyo", "department": "Orthopedics", "weight": 10, "notes": "Nepali: ankle/foot sprain"},
    {"keyword": "haddi dukhxa", "department": "Orthopedics", "weight": 9, "notes": "Nepali: bone pain"},
    {"keyword": "haat khutta dukhxa", "department": "Orthopedics", "weight": 8, "notes": "Nepali: limb/musculoskeletal ache"},
    {"keyword": "baath", "department": "Orthopedics", "weight": 9, "notes": "Nepali: arthritis / joint stiffness"},
    {"keyword": "घुँडा दुख्छ", "department": "Orthopedics", "weight": 10, "notes": "Nepali Devanagari: knee pain"},
    {"keyword": "कम्मर दुख्छ", "department": "Orthopedics", "weight": 10, "notes": "Nepali Devanagari: back pain"},
    {"keyword": "जोर्नी दुख्छ", "department": "Orthopedics", "weight": 10, "notes": "Nepali Devanagari: joint pain"},
    # Gastroenterology (Gastroenterology, Hepatology and Endoscopy)
    {"keyword": "stomach pain", "department": "Gastroenterology", "weight": 10, "notes": "Abdominal / gastric evaluation"},
    {"keyword": "abdominal pain", "department": "Gastroenterology", "weight": 10, "notes": "Gastrointestinal evaluation"},
    {"keyword": "bloating", "department": "Gastroenterology", "weight": 9, "notes": "Abdominal bloating / gas"},
    {"keyword": "gastritis", "department": "Gastroenterology", "weight": 10, "notes": "Gastric / acid reflux review"},
    {"keyword": "diarrhea", "department": "Gastroenterology", "weight": 9, "notes": "Loose stools / GI clinic"},
    {"keyword": "constipation", "department": "Gastroenterology", "weight": 8, "notes": "Bowel motility review"},
    {"keyword": "indigestion", "department": "Gastroenterology", "weight": 9, "notes": "Dyspepsia / digestive care"},
    {"keyword": "pet gududud hunxa", "department": "Gastroenterology", "weight": 10, "notes": "Nepali: stomach rumbling / indigestion"},
    {"keyword": "pet gudgud hunxa", "department": "Gastroenterology", "weight": 10, "notes": "Nepali: stomach rumbling / gas"},
    {"keyword": "pet dukhxa", "department": "Gastroenterology", "weight": 10, "notes": "Nepali: stomach / abdominal pain"},
    {"keyword": "pet fulxa", "department": "Gastroenterology", "weight": 10, "notes": "Nepali: abdominal bloating"},
    {"keyword": "pet polxa", "department": "Gastroenterology", "weight": 10, "notes": "Nepali: epigastric burning / acidity"},
    {"keyword": "pet katxa", "department": "Gastroenterology", "weight": 9, "notes": "Nepali: abdominal cramps"},
    {"keyword": "gastric hunxa", "department": "Gastroenterology", "weight": 10, "notes": "Nepali: gastritis / acid reflux"},
    {"keyword": "amilo pani aauxa", "department": "Gastroenterology", "weight": 10, "notes": "Nepali: sour regurgitation / GERD"},
    {"keyword": "dakar aauxa", "department": "Gastroenterology", "weight": 8, "notes": "Nepali: belching / gas"},
    {"keyword": "pakhala lagxa", "department": "Gastroenterology", "weight": 10, "notes": "Nepali: diarrhea / loose motion"},
    {"keyword": "jhada pakhala", "department": "Gastroenterology", "weight": 10, "notes": "Nepali: acute gastroenteritis"},
    {"keyword": "kabjiyat", "department": "Gastroenterology", "weight": 9, "notes": "Nepali: constipation"},
    {"keyword": "bhok lagdaina", "department": "Gastroenterology", "weight": 8, "notes": "Nepali: loss of appetite"},
    {"keyword": "jandis", "department": "Gastroenterology", "weight": 10, "notes": "Nepali: jaundice / hepatology review"},
    {"keyword": "पेट दुख्छ", "department": "Gastroenterology", "weight": 10, "notes": "Nepali Devanagari: stomach pain"},
    {"keyword": "ग्यास्ट्रिक", "department": "Gastroenterology", "weight": 10, "notes": "Nepali Devanagari: gastritis"},
    {"keyword": "पखाला", "department": "Gastroenterology", "weight": 10, "notes": "Nepali Devanagari: diarrhea"},
    # Pulmonology (Pulmonary, Critical Care & Sleep Medicine)
    {"keyword": "persistent cough", "department": "Pulmonology", "weight": 10, "notes": "Chronic cough / airway clinic"},
    {"keyword": "asthma", "department": "Pulmonology", "weight": 10, "notes": "Bronchial asthma review"},
    {"keyword": "wheezing", "department": "Pulmonology", "weight": 10, "notes": "Airway / pulmonary evaluation"},
    {"keyword": "breathing difficulty", "department": "Pulmonology", "weight": 10, "notes": "Dyspnea / lung clinic"},
    {"keyword": "khoki lagxa", "department": "Pulmonology", "weight": 10, "notes": "Nepali: cough"},
    {"keyword": "sukkha khoki", "department": "Pulmonology", "weight": 10, "notes": "Nepali: dry cough"},
    {"keyword": "khakar aauxa", "department": "Pulmonology", "weight": 9, "notes": "Nepali: sputum / phlegm"},
    {"keyword": "saas ferna garo", "department": "Pulmonology", "weight": 10, "notes": "Nepali: difficulty breathing"},
    {"keyword": "saas fulxa", "department": "Pulmonology", "weight": 10, "notes": "Nepali: shortness of breath"},
    {"keyword": "dum badhyo", "department": "Pulmonology", "weight": 10, "notes": "Nepali: asthma / breathlessness"},
    {"keyword": "chhati ghyarghyar hunxa", "department": "Pulmonology", "weight": 10, "notes": "Nepali: chest wheezing"},
    {"keyword": "खोकी", "department": "Pulmonology", "weight": 10, "notes": "Nepali Devanagari: cough"},
    {"keyword": "सास फेर्न गाह्रो", "department": "Pulmonology", "weight": 10, "notes": "Nepali Devanagari: breathing difficulty"},
    # Neurology
    {"keyword": "tauko dukhxa", "department": "Neurology", "weight": 10, "notes": "Nepali: headache"},
    {"keyword": "adha tauko dukhxa", "department": "Neurology", "weight": 10, "notes": "Nepali: migraine / unilateral headache"},
    {"keyword": "tauko bhari hunxa", "department": "Neurology", "weight": 9, "notes": "Nepali: head heaviness"},
    {"keyword": "chakkar lagxa", "department": "Neurology", "weight": 10, "notes": "Nepali: dizziness / vertigo"},
    {"keyword": "ringata lagxa", "department": "Neurology", "weight": 10, "notes": "Nepali: giddiness / vertigo"},
    {"keyword": "haat khutta jhamjhamauxa", "department": "Neurology", "weight": 10, "notes": "Nepali: numbness / tingling in limbs"},
    {"keyword": "haat kamxa", "department": "Neurology", "weight": 9, "notes": "Nepali: hand tremor"},
    {"keyword": "mirgi", "department": "Neurology", "weight": 10, "notes": "Nepali: seizures / epilepsy"},
    {"keyword": "behosh hunxa", "department": "Neurology", "weight": 10, "notes": "Nepali: fainting / loss of consciousness"},
    {"keyword": "टाउको दुख्छ", "department": "Neurology", "weight": 10, "notes": "Nepali Devanagari: headache"},
    {"keyword": "चक्कर लाग्छ", "department": "Neurology", "weight": 10, "notes": "Nepali Devanagari: dizziness"},
    # Dermatology (Dermato-Venereology & Cosmetology)
    {"keyword": "chala chilauxa", "department": "Dermatology", "weight": 10, "notes": "Nepali: itchy skin"},
    {"keyword": "jyu chilauxa", "department": "Dermatology", "weight": 9, "notes": "Nepali: body itching"},
    {"keyword": "bimira aauxa", "department": "Dermatology", "weight": 10, "notes": "Nepali: skin rashes / hives"},
    {"keyword": "rato dhabba", "department": "Dermatology", "weight": 9, "notes": "Nepali: red skin spots"},
    {"keyword": "kapal jharxa", "department": "Dermatology", "weight": 9, "notes": "Nepali: hair fall"},
    {"keyword": "dandifor", "department": "Dermatology", "weight": 10, "notes": "Nepali: acne / pimples"},
    {"keyword": "dad", "department": "Dermatology", "weight": 9, "notes": "Nepali: ringworm / fungal rash"},
    {"keyword": "chala sukkha hunxa", "department": "Dermatology", "weight": 8, "notes": "Nepali: dry skin"},
    {"keyword": "छाला चिलाउँछ", "department": "Dermatology", "weight": 10, "notes": "Nepali Devanagari: itchy skin"},
    # Gynecology (Obstetrics and Gynaecology)
    {"keyword": "mahinawari dukhxa", "department": "Gynecology", "weight": 10, "notes": "Nepali: painful menstruation"},
    {"keyword": "mahinawari gadbadi", "department": "Gynecology", "weight": 10, "notes": "Nepali: irregular periods"},
    {"keyword": "period dukhxa", "department": "Gynecology", "weight": 10, "notes": "Nepali/English: dysmenorrhea"},
    {"keyword": "tallo pet dukhxa", "department": "Gynecology", "weight": 9, "notes": "Nepali: lower abdominal / pelvic pain"},
    {"keyword": "seto pani bagxa", "department": "Gynecology", "weight": 9, "notes": "Nepali: vaginal discharge"},
    {"keyword": "ragat dherai bagxa", "department": "Gynecology", "weight": 10, "notes": "Nepali: heavy menstrual bleeding"},
    {"keyword": "garbhawati checkup", "department": "Gynecology", "weight": 10, "notes": "Nepali: antenatal / pregnancy checkup"},
    {"keyword": "महिनावारी दुख्छ", "department": "Gynecology", "weight": 10, "notes": "Nepali Devanagari: painful periods"},
    # Pediatrics (Paediatrics)
    {"keyword": "bachha lai jworo", "department": "Pediatrics", "weight": 10, "notes": "Nepali: child fever"},
    {"keyword": "bachha lai khoki", "department": "Pediatrics", "weight": 10, "notes": "Nepali: pediatric cough"},
    {"keyword": "bachha ko pet dukhxa", "department": "Pediatrics", "weight": 9, "notes": "Nepali: child stomach ache"},
    {"keyword": "bachha lai pakhala", "department": "Pediatrics", "weight": 10, "notes": "Nepali: child diarrhea"},
    {"keyword": "bachha ko khop", "department": "Pediatrics", "weight": 10, "notes": "Nepali: child vaccination"},
    # ENT (ENT-Head and Neck Surgery)
    {"keyword": "ghati dukhxa", "department": "ENT", "weight": 10, "notes": "Nepali: sore throat"},
    {"keyword": "ghati khaskhas hunxa", "department": "ENT", "weight": 9, "notes": "Nepali: throat irritation"},
    {"keyword": "kaan dukhxa", "department": "ENT", "weight": 10, "notes": "Nepali: ear pain"},
    {"keyword": "kaan bajxa", "department": "ENT", "weight": 9, "notes": "Nepali: tinnitus / ear ringing"},
    {"keyword": "kaan bata pip", "department": "ENT", "weight": 10, "notes": "Nepali: ear discharge"},
    {"keyword": "naak banda hunxa", "department": "ENT", "weight": 9, "notes": "Nepali: nasal congestion"},
    {"keyword": "naak bata ragat", "department": "ENT", "weight": 10, "notes": "Nepali: nosebleed / epistaxis"},
    {"keyword": "pinas", "department": "ENT", "weight": 10, "notes": "Nepali: sinusitis"},
    {"keyword": "swor basyo", "department": "ENT", "weight": 8, "notes": "Nepali: hoarse voice"},
    {"keyword": "घाँटी दुख्छ", "department": "ENT", "weight": 10, "notes": "Nepali Devanagari: sore throat"},
    {"keyword": "कान दुख्छ", "department": "ENT", "weight": 10, "notes": "Nepali Devanagari: ear pain"},
    {"keyword": "पिनास", "department": "ENT", "weight": 10, "notes": "Nepali Devanagari: sinusitis"},
    # Psychiatry (Psychiatry and Clinical Psychology)
    {"keyword": "anxiety", "department": "Psychiatry", "weight": 10, "notes": "Anxiety & panic management"},
    {"keyword": "depression", "department": "Psychiatry", "weight": 10, "notes": "Mood & mental health clinic"},
    {"keyword": "insomnia", "department": "Psychiatry", "weight": 10, "notes": "Sleep disorders review"},
    {"keyword": "stress", "department": "Psychiatry", "weight": 9, "notes": "Stress & counseling support"},
    {"keyword": "nindra lagdaina", "department": "Psychiatry", "weight": 10, "notes": "Nepali: insomnia / sleeplessness"},
    {"keyword": "tanaab hunxa", "department": "Psychiatry", "weight": 9, "notes": "Nepali: stress / mental tension"},
    {"keyword": "man aattinxa", "department": "Psychiatry", "weight": 10, "notes": "Nepali: anxiety / panic"},
    {"keyword": "man bechain hunxa", "department": "Psychiatry", "weight": 9, "notes": "Nepali: restlessness / worry"},
    {"keyword": "chinta lagxa", "department": "Psychiatry", "weight": 9, "notes": "Nepali: persistent worry"},
    {"keyword": "tension hunxa", "department": "Psychiatry", "weight": 8, "notes": "Nepali/colloquial: mental stress"},
    {"keyword": "udasi lagxa", "department": "Psychiatry", "weight": 9, "notes": "Nepali: low mood / sadness"},
    {"keyword": "निद्रा लाग्दैन", "department": "Psychiatry", "weight": 10, "notes": "Nepali Devanagari: insomnia"},
    {"keyword": "तनाव", "department": "Psychiatry", "weight": 9, "notes": "Nepali Devanagari: stress"},
    # Ophthalmology
    {"keyword": "eye pain", "department": "Ophthalmology", "weight": 10, "notes": "Ocular / eye pain review"},
    {"keyword": "blurred vision", "department": "Ophthalmology", "weight": 10, "notes": "Visual acuity / eye clinic"},
    {"keyword": "red eye", "department": "Ophthalmology", "weight": 9, "notes": "Conjunctivitis / eye redness"},
    {"keyword": "aankha dukhxa", "department": "Ophthalmology", "weight": 10, "notes": "Nepali: eye pain"},
    {"keyword": "aankha polxa", "department": "Ophthalmology", "weight": 10, "notes": "Nepali: burning eyes"},
    {"keyword": "aankha dhamilo dekhinxa", "department": "Ophthalmology", "weight": 10, "notes": "Nepali: blurred vision"},
    {"keyword": "aankha rato hunxa", "department": "Ophthalmology", "weight": 9, "notes": "Nepali: red eyes"},
    {"keyword": "aankha chilauxa", "department": "Ophthalmology", "weight": 9, "notes": "Nepali: itchy eyes"},
    {"keyword": "aankha bata pani aauxa", "department": "Ophthalmology", "weight": 8, "notes": "Nepali: watery eyes"},
    {"keyword": "आँखा दुख्छ", "department": "Ophthalmology", "weight": 10, "notes": "Nepali Devanagari: eye pain"},
    # Dentistry
    {"keyword": "toothache", "department": "Dentistry", "weight": 10, "notes": "Dental pain / cavity check"},
    {"keyword": "gum bleeding", "department": "Dentistry", "weight": 9, "notes": "Periodontal / gum review"},
    {"keyword": "dental checkup", "department": "Dentistry", "weight": 9, "notes": "Routine dental exam"},
    {"keyword": "daat dukhxa", "department": "Dentistry", "weight": 10, "notes": "Nepali: toothache"},
    {"keyword": "gija bata ragat", "department": "Dentistry", "weight": 10, "notes": "Nepali: bleeding gums"},
    {"keyword": "daat siriring hunxa", "department": "Dentistry", "weight": 9, "notes": "Nepali: tooth sensitivity"},
    {"keyword": "daat kira lagyo", "department": "Dentistry", "weight": 10, "notes": "Nepali: dental cavity"},
    {"keyword": "mukha ganda aauxa", "department": "Dentistry", "weight": 8, "notes": "Nepali: halitosis / oral care"},
    {"keyword": "दाँत दुख्छ", "department": "Dentistry", "weight": 10, "notes": "Nepali Devanagari: toothache"},
    # Urology (Urology and Kidney Transplantation)
    {"keyword": "burning urination", "department": "Urology", "weight": 10, "notes": "Dysuria / urinary evaluation"},
    {"keyword": "kidney stone", "department": "Urology", "weight": 10, "notes": "Renal calculus / urology care"},
    {"keyword": "urinary infection", "department": "Urology", "weight": 10, "notes": "UTI evaluation"},
    {"keyword": "pisab polxa", "department": "Urology", "weight": 10, "notes": "Nepali: burning urination"},
    {"keyword": "pisab ferda dukhxa", "department": "Urology", "weight": 10, "notes": "Nepali: painful urination"},
    {"keyword": "pisab chhito chhito lagxa", "department": "Urology", "weight": 9, "notes": "Nepali: frequent urination"},
    {"keyword": "pathari", "department": "Urology", "weight": 10, "notes": "Nepali: kidney / urinary stone"},
    {"keyword": "पिसाब पोल्छ", "department": "Urology", "weight": 10, "notes": "Nepali Devanagari: burning urination"},
    # Nephrology (Nephrology & Kidney Transplantation)
    {"keyword": "mirgaula dukhxa", "department": "Nephrology", "weight": 10, "notes": "Nepali: kidney / flank discomfort"},
    {"keyword": "khutta sunniyo", "department": "Nephrology", "weight": 9, "notes": "Nepali: leg swelling / edema"},
]


MEDICAL_CONDITIONS_CATALOG: list[dict[str, Any]] = [
    {
        "condition_name": "Hypertension",
        "statuses": ["active", "under_monitoring"],
        "severities": ["mild", "moderate"],
        "medications": ["Amlodipine 5 mg OD", "Losartan 50 mg OD", "Lifestyle sodium reduction"],
        "previous_diagnoses": "Stage 1 essential hypertension recorded during prior OPD screening",
        "previous_consultations": "Cardiology & General Medicine BP monitoring visits",
    },
    {
        "condition_name": "Type 2 diabetes",
        "statuses": ["active", "under_monitoring"],
        "severities": ["mild", "moderate"],
        "medications": ["Metformin 500 mg BID", "Metformin 850 mg OD"],
        "previous_diagnoses": "Non-insulin dependent Type 2 diabetes mellitus",
        "previous_consultations": "Quarterly HbA1c and dietary counseling follow-up",
    },
    {
        "condition_name": "Asthma",
        "statuses": ["active", "under_monitoring", "resolved"],
        "severities": ["mild", "moderate"],
        "medications": ["Budesonide/Formoterol inhaler PRN", "Salbutamol MDI rescue inhaler"],
        "previous_diagnoses": "Mild persistent bronchial asthma triggered by Kathmandu dust/cold",
        "previous_consultations": "General Medicine respiratory review",
    },
    {
        "condition_name": "Migraine",
        "statuses": ["active", "under_monitoring", "resolved"],
        "severities": ["mild", "moderate"],
        "medications": ["Propranolol 40 mg OD", "Sumatriptan 50 mg PRN"],
        "previous_diagnoses": "Episodic migraine without aura",
        "previous_consultations": "Neurology headache clinic assessment",
    },
    {
        "condition_name": "Hypothyroidism",
        "statuses": ["active", "under_monitoring"],
        "severities": ["mild", "moderate"],
        "medications": ["Levothyroxine 50 mcg OD before breakfast", "Levothyroxine 25 mcg OD"],
        "previous_diagnoses": "Primary hypothyroidism on stable thyroid hormone replacement",
        "previous_consultations": "Routine TSH follow-up in General Medicine",
    },
    {
        "condition_name": "GERD",
        "statuses": ["active", "resolved", "under_monitoring"],
        "severities": ["mild", "moderate"],
        "medications": ["Pantoprazole 40 mg OD", "Ranitidine/Antacid PRN"],
        "previous_diagnoses": "Chronic gastro-esophageal reflux disease",
        "previous_consultations": "General Medicine outpatient dietary & PPI review",
    },
    {
        "condition_name": "Seasonal allergies",
        "statuses": ["active", "resolved", "under_monitoring"],
        "severities": ["mild"],
        "medications": ["Fexofenadine 120 mg OD", "Fluticasone nasal spray OD"],
        "previous_diagnoses": "Seasonal allergic rhinitis during spring pollen & dry winter months",
        "previous_consultations": "ENT and Dermatology allergy screening",
    },
    {
        "condition_name": "Osteoarthritis",
        "statuses": ["active", "under_monitoring"],
        "severities": ["mild", "moderate"],
        "medications": ["Calcium + Vitamin D3 OD", "Topical Diclofenac gel PRN"],
        "previous_diagnoses": "Early bilateral knee degenerative joint changes",
        "previous_consultations": "Orthopedics physiotherapy & joint care review",
    },
]

KNOWN_ALLERGIES_POOL: list[tuple[str, str]] = [
    ("None known", "none"),
    ("None known", "none"),
    ("None known", "none"),
    ("None known", "none"),
    ("Penicillin", "penicillin"),
    ("Sulfonamides", "sulfa"),
    ("Aspirin / NSAIDs", "aspirin"),
    ("Dust mites", "none"),
    ("Seasonal pollen", "none"),
    ("Shellfish", "none"),
    ("Latex", "none"),
]

MALE_FIRST_NAMES: list[str] = [
    "Aarav", "Aayush", "Abhishek", "Aditya", "Amrit", "Anil", "Anish", "Anjan",
    "Arjun", "Ashish", "Bikash", "Binod", "Bipul", "Bishal", "Buddha", "Dipak",
    "Dipesh", "Ganesh", "Gaurav", "Hari", "Hemant", "Ishwor", "Janak", "Kailash",
    "Kamal", "Keshab", "Kiran", "Krishna", "Laxman", "Mahesh", "Manish", "Manoj",
    "Milan", "Nabin", "Narendra", "Niraj", "Nischal", "Prakash", "Pramod", "Prashant",
    "Pratik", "Prem", "Pujan", "Rabin", "Rajendra", "Rajesh", "Ramesh", "Ranjan",
    "Roshan", "Sagar", "Sajan", "Sandeep", "Sanjay", "Santosh", "Saroj", "Saurav",
    "Shankar", "Shiva", "Subash", "Sudip", "Sujan", "Suman", "Sunil", "Suraj",
    "Suresh", "Surya", "Umesh", "Uttam", "Vivek", "Yogesh",
]

FEMALE_FIRST_NAMES: list[str] = [
    "Aakriti", "Aarati", "Alina", "Alisha", "Anisha", "Anita", "Anjali", "Anju",
    "Archana", "Asmita", "Astha", "Babita", "Bandana", "Barsha", "Bina", "Binita",
    "Bipana", "Chandra", "Deepa", "Devi", "Dikshya", "Dipika", "Durga", "Ganga",
    "Gita", "Indira", "Janaki", "Jyoti", "Kabita", "Kalpana", "Kamala", "Karuna",
    "Kopila", "Kriti", "Kritika", "Laxmi", "Mina", "Mira", "Monica", "Nabina",
    "Namrata", "Nirmala", "Nisha", "Pabitra", "Pooja", "Prabha", "Prakriti", "Pramila",
    "Prativa", "Priya", "Puja", "Punam", "Radha", "Ranjana", "Rashmi", "Rekha",
    "Renu", "Ritu", "Roshni", "Sabina", "Sabitri", "Sajana", "Samiksha", "Sangita",
    "Sanjita", "Sapana", "Sarita", "Shanti", "Sharmila", "Shristi", "Sita", "Smriti",
    "Sneha", "Srijana", "Subina", "Sujata", "Sumitra", "Sunita", "Sushila", "Sushma",
    "Swastika", "Tara", "Urmila", "Usha",
]

NEPALI_SURNAMES: list[str] = [
    "Shrestha", "Maharjan", "Thapa", "Gurung", "Adhikari", "Karki", "Tamang", "Rai",
    "Limbu", "Paudel", "Pokharel", "Basnet", "Bhandari", "Subedi", "Dahal", "Shakya",
    "Tuladhar", "Amatya", "Manandhar", "Ghimire", "Regmi", "Acharya", "Joshi", "Bista",
    "Rana", "Khadka", "Neupane", "Sapkota", "Pandey", "Chhetri", "Koirala", "Bhattarai",
    "Devkota", "Rijal", "Khatri", "Prajapati", "Dangol", "Bajracharya", "Malla", "KC",
]

KATHMANDU_VALLEY_LOCATIONS: list[tuple[str, str, int, int]] = [
    ("Kathmandu Metropolitan", "New Baneshwor", 10, 10),
    ("Kathmandu Metropolitan", "Lazimpat", 2, 2),
    ("Kathmandu Metropolitan", "Maharajgunj", 3, 3),
    ("Kathmandu Metropolitan", "Baluwatar", 4, 4),
    ("Kathmandu Metropolitan", "Chabahil", 7, 7),
    ("Kathmandu Metropolitan", "Bouddha", 6, 6),
    ("Kathmandu Metropolitan", "Kalanki", 14, 14),
    ("Kathmandu Metropolitan", "Koteshwor", 32, 32),
    ("Kathmandu Metropolitan", "Swayambhu", 15, 15),
    ("Kathmandu Metropolitan", "Naxal", 1, 1),
    ("Kathmandu Metropolitan", "Thapathali", 11, 11),
    ("Kathmandu Metropolitan", "Kalimati", 13, 13),
    ("Lalitpur Metropolitan", "Jawalakhel", 4, 4),
    ("Lalitpur Metropolitan", "Patan Dhoka", 16, 16),
    ("Lalitpur Metropolitan", "Kupondole", 1, 1),
    ("Lalitpur Metropolitan", "Satdobato", 15, 15),
    ("Lalitpur Metropolitan", "Sanepa", 2, 2),
    ("Lalitpur Metropolitan", "Imadol (Mahalaxmi)", 1, 4),
    ("Bhaktapur Municipality", "Kamalbinayak", 10, 10),
    ("Bhaktapur Municipality", "Sallaghari", 1, 1),
    ("Suryabinayak Municipality", "Suryabinayak", 6, 8),
    ("Madhyapur Thimi", "Gatthaghar", 3, 3),
    ("Kirtipur Municipality", "Naya Bazar", 9, 9),
    ("Budhanilkantha Municipality", "Chapali", 2, 5),
    ("Tokha Municipality", "Gongabu", 9, 11),
]

BLOOD_GROUPS_WEIGHTED: list[tuple[str, float]] = [
    ("O+", 0.34),
    ("A+", 0.28),
    ("B+", 0.24),
    ("AB+", 0.07),
    ("O-", 0.03),
    ("A-", 0.02),
    ("B-", 0.015),
    ("AB-", 0.005),
]

BOOKING_CHANNELS_WEIGHTED: list[tuple[str, float]] = [
    ("website", 0.28),
    ("mobile_app", 0.26),
    ("ai_booking_agent", 0.20),
    ("call_center", 0.14),
    ("walk_in", 0.12),
]

CANCELLATION_REASONS: list[str] = [
    "Patient rescheduled due to personal commitment",
    "Work travel outside Kathmandu Valley",
    "Symptoms resolved prior to appointment date",
    "Transport delay due to valley traffic",
    "Requested transfer to earlier morning slot",
]


EXTRA_DEPARTMENT_TEMPLATES: dict[str, dict[str, Any]] = {
    "Oncology": {
        "visit_reasons": [
            "Multidisciplinary oncology consultation and staging review",
            "Follow-up after chemotherapy cycle and blood counts",
            "Breast lump evaluation and biopsy review",
            "Radiation / targeted therapy counseling",
        ],
        "diagnoses": [
            {"icd10": "Z51.1", "name": "Follow-up examination after antineoplastic therapy", "severities": ["mild", "moderate"]},
            {"icd10": "D48.9", "name": "Neoplasm under specialist evaluation", "severities": ["moderate"]},
        ],
        "medications": [
            {"name": "Ondansetron", "dosage": "8 mg", "frequency": "BID PRN", "duration_days": 5, "instructions": "Take 30 minutes before meals if nauseated.", "allergy_tag": "none"},
            {"name": "Pantoprazole", "dosage": "40 mg", "frequency": "Once daily", "duration_days": 14, "instructions": "Take before breakfast.", "allergy_tag": "none"},
        ],
        "lab_tests": [
            {"name": "Complete Blood Count (CBC) & Tumor Markers", "category": "Hematology/Oncology", "fee_npr": 2400, "normal_result": "Adequate neutrophil and platelet counts.", "abnormal_result": "Mild therapy-related anemia noted."},
        ],
    },
    "Gastroenterology": {
        "visit_reasons": [
            "Upper abdominal discomfort and persistent heartburn",
            "Liver enzyme elevation and fatty liver review",
            "Endoscopy pre-procedure evaluation",
            "Chronic altered bowel habits and bloating",
        ],
        "diagnoses": [
            {"icd10": "K21.9", "name": "Gastro-esophageal reflux disease", "severities": ["mild", "moderate"]},
            {"icd10": "K76.0", "name": "Metabolic fatty liver evaluation", "severities": ["mild", "moderate"]},
        ],
        "medications": [
            {"name": "Esomeprazole", "dosage": "40 mg", "frequency": "Once daily", "duration_days": 28, "instructions": "Take 30 minutes before breakfast.", "allergy_tag": "none"},
            {"name": "Ursodeoxycholic Acid", "dosage": "300 mg", "frequency": "BID", "duration_days": 30, "instructions": "Take after meals.", "allergy_tag": "none"},
        ],
        "lab_tests": [
            {"name": "Liver Function Test (LFT) & Abdominal USG", "category": "Gastroenterology", "fee_npr": 1850, "normal_result": "Normal bilirubin and hepatic echotexture.", "abnormal_result": "Grade I fatty liver changes noted."},
        ],
    },
    "Nephrology": {
        "visit_reasons": [
            "Elevated serum creatinine and kidney function review",
            "Kidney stone flank discomfort evaluation",
            "Urinary frequency and burning sensation",
            "Renal transplant / hypertension follow-up",
        ],
        "diagnoses": [
            {"icd10": "N18.2", "name": "Early chronic kidney disease monitoring", "severities": ["mild", "moderate"]},
            {"icd10": "N20.0", "name": "Renal calculus under evaluation", "severities": ["mild", "moderate"]},
        ],
        "medications": [
            {"name": "Potassium Citrate Solution", "dosage": "10 mL", "frequency": "TID diluted", "duration_days": 14, "instructions": "Dilute in a glass of water after meals.", "allergy_tag": "none"},
            {"name": "Amlodipine", "dosage": "5 mg", "frequency": "Once daily", "duration_days": 30, "instructions": "Take every morning.", "allergy_tag": "none"},
        ],
        "lab_tests": [
            {"name": "Renal Function Test (RFT) & Urine R/M", "category": "Nephrology", "fee_npr": 950, "normal_result": "Normal urea, creatinine, and electrolytes.", "abnormal_result": "Trace proteinuria; repeat in 4 weeks."},
        ],
    },
    "Ophthalmology": {
        "visit_reasons": [
            "Blurred distance vision and eye strain",
            "Dry itchy eyes and redness",
            "Diabetic retinal screening",
            "Cataract surgical evaluation",
        ],
        "diagnoses": [
            {"icd10": "H52.1", "name": "Refractive error / myopia", "severities": ["mild"]},
            {"icd10": "H10.1", "name": "Allergic conjunctivitis", "severities": ["mild"]},
        ],
        "medications": [
            {"name": "Carboxymethylcellulose Eye Drops", "dosage": "0.5%", "frequency": "QID", "duration_days": 30, "instructions": "Instill 1 drop in both eyes.", "allergy_tag": "none"},
            {"name": "Olopatadine Eye Drops", "dosage": "0.1%", "frequency": "BID", "duration_days": 14, "instructions": "Instill 1 drop twice daily.", "allergy_tag": "none"},
        ],
        "lab_tests": [
            {"name": "Slit-Lamp & Fundus Examination", "category": "Ophthalmology", "fee_npr": 800, "normal_result": "Clear media and normal optic disc.", "abnormal_result": "Early nuclear lens sclerosis noted."},
        ],
    },
    "Dentistry": {
        "visit_reasons": [
            "Tooth sensitivity and molar pain",
            "Routine dental scaling and oral checkup",
            "Bleeding gums and periodontal review",
        ],
        "diagnoses": [
            {"icd10": "K02.9", "name": "Dental caries", "severities": ["mild", "moderate"]},
            {"icd10": "K05.1", "name": "Chronic gingivitis", "severities": ["mild"]},
        ],
        "medications": [
            {"name": "Chlorhexidine Mouthwash", "dosage": "0.2%", "frequency": "BID rinse", "duration_days": 10, "instructions": "Rinse 10 mL for 30 seconds after brushing.", "allergy_tag": "none"},
            {"name": "Paracetamol", "dosage": "500 mg", "frequency": "TID PRN", "duration_days": 3, "instructions": "Take after meals if dental pain persists.", "allergy_tag": "none"},
        ],
        "lab_tests": [
            {"name": "Dental Intraoral Periapical X-Ray", "category": "Dental Imaging", "fee_npr": 450, "normal_result": "No periapical abscess seen.", "abnormal_result": "Occlusal caries extending to dentin."},
        ],
    },
    "Psychiatry": {
        "visit_reasons": [
            "Persistent insomnia and work stress",
            "Anxiety and mood evaluation follow-up",
            "Counseling and stress management review",
        ],
        "diagnoses": [
            {"icd10": "G47.0", "name": "Primary insomnia under management", "severities": ["mild", "moderate"]},
            {"icd10": "F41.1", "name": "Generalized anxiety symptoms", "severities": ["mild", "moderate"]},
        ],
        "medications": [
            {"name": "Melatonin", "dosage": "3 mg", "frequency": "Once nightly", "duration_days": 14, "instructions": "Take 45 minutes before bedtime.", "allergy_tag": "none"},
            {"name": "Escitalopram", "dosage": "10 mg", "frequency": "Once daily", "duration_days": 30, "instructions": "Take every morning after breakfast.", "allergy_tag": "none"},
        ],
        "lab_tests": [
            {"name": "Thyroid Stimulating Hormone (TSH) & Vitamin B12", "category": "Biochemistry", "fee_npr": 1100, "normal_result": "Metabolic parameters within normal limits.", "abnormal_result": "Borderline low Vitamin B12 noted."},
        ],
    },
    "Pulmonology": {
        "visit_reasons": [
            "Chronic dry cough and breathlessness on exertion",
            "Snoring and daytime sleepiness evaluation",
            "Asthma inhaler technique and spirometry review",
        ],
        "diagnoses": [
            {"icd10": "J45.9", "name": "Bronchial asthma follow-up", "severities": ["mild", "moderate"]},
            {"icd10": "G47.3", "name": "Sleep apnea evaluation", "severities": ["mild", "moderate"]},
        ],
        "medications": [
            {"name": "Budesonide / Formoterol Inhaler", "dosage": "200/6 mcg", "frequency": "BID", "duration_days": 30, "instructions": "Rinse mouth thoroughly after each inhalation.", "allergy_tag": "none"},
            {"name": "Montelukast", "dosage": "10 mg", "frequency": "Once nightly", "duration_days": 30, "instructions": "Take at bedtime.", "allergy_tag": "none"},
        ],
        "lab_tests": [
            {"name": "Spirometry (Pulmonary Function Test)", "category": "Pulmonology", "fee_npr": 1600, "normal_result": "Normal FEV1/FVC ratio.", "abnormal_result": "Mild reversible airway obstruction."},
        ],
    },
}


def get_clinical_catalog_for_department(dept_name: str) -> dict[str, Any]:
    """Map any real Nepal Mediciti department name to an appropriate synthetic clinical template."""
    by_name = {item["name"]: item for item in DEPARTMENTS_CATALOG}
    lower = dept_name.lower()

    if any(k in lower for k in ("cardio", "heart", "vascular", "thoracic")):
        return by_name["Cardiology"]
    if any(k in lower for k in ("neuro", "stroke")):
        return by_name["Neurology"]
    if any(k in lower for k in ("ortho", "spine", "joint", "physio", "rheumat", "chiropract")):
        return by_name["Orthopedics"]
    if any(k in lower for k in ("paediat", "pediat", "neonat", "child")):
        return by_name["Pediatrics"]
    if any(k in lower for k in ("dermat", "cosmet", "skin", "plastic")):
        return by_name["Dermatology"]
    if any(k in lower for k in ("gynae", "gynec", "obstet", "breast")):
        return by_name["Gynecology"]
    if any(k in lower for k in ("ent", "otolaryng", "head and neck", "head & neck")):
        return by_name["ENT"]
    if any(k in lower for k in ("oncol", "hematol")):
        return EXTRA_DEPARTMENT_TEMPLATES["Oncology"]
    if any(k in lower for k in ("gastro", "hepat", "digest", "colorectal", "biliary")):
        return EXTRA_DEPARTMENT_TEMPLATES["Gastroenterology"]
    if any(k in lower for k in ("nephr", "urol", "kidney")):
        return EXTRA_DEPARTMENT_TEMPLATES["Nephrology"]
    if "ophthalm" in lower:
        return EXTRA_DEPARTMENT_TEMPLATES["Ophthalmology"]
    if "dent" in lower:
        return EXTRA_DEPARTMENT_TEMPLATES["Dentistry"]
    if any(k in lower for k in ("psych", "mental")):
        return EXTRA_DEPARTMENT_TEMPLATES["Psychiatry"]
    if any(k in lower for k in ("pulmon", "sleep", "respirat")):
        return EXTRA_DEPARTMENT_TEMPLATES["Pulmonology"]
    return by_name["General Medicine"]


_MUNICIPALITY_ALIASES: dict[str, str] = {
    "kathmandu": "Kathmandu Metropolitan",
    "kathmandu metropolitan": "Kathmandu Metropolitan",
    "kathmandu metropolitan city": "Kathmandu Metropolitan",
    "lalitpur": "Lalitpur Metropolitan",
    "lalitpur metropolitan": "Lalitpur Metropolitan",
    "lalitpur metropolitan city": "Lalitpur Metropolitan",
    "patan": "Lalitpur Metropolitan",
    "bhaktapur": "Bhaktapur Municipality",
    "bhaktapur municipality": "Bhaktapur Municipality",
    "suryabinayak": "Suryabinayak Municipality",
    "suryabinayak municipality": "Suryabinayak Municipality",
    "madhyapur thimi": "Madhyapur Thimi",
    "thimi": "Madhyapur Thimi",
    "kirtipur": "Kirtipur Municipality",
    "kirtipur municipality": "Kirtipur Municipality",
    "budhanilkantha": "Budhanilkantha Municipality",
    "budhanilkantha municipality": "Budhanilkantha Municipality",
    "tokha": "Tokha Municipality",
    "tokha municipality": "Tokha Municipality",
    "mahalaxmi": "Lalitpur Metropolitan",
}


def parse_nepal_location(address: str) -> tuple[str, str]:
    """Extract normalized (municipality, location_area) from a Nepal residential address."""
    cleaned = " ".join((address or "").strip().split())
    if not cleaned:
        return "Other / Unspecified", "Unspecified"

    parts = [p.strip() for p in cleaned.split(",") if p.strip()]
    # Strip trailing generic valley/country tokens
    while len(parts) > 1 and parts[-1].lower() in ("kathmandu valley", "nepal", "bagmati"):
        parts.pop()

    # Strip leading "Ward N" / "Ward No. N" token
    non_ward = [
        p for p in parts
        if not (p.lower().startswith("ward ") or p.lower().startswith("ward-"))
    ]
    if not non_ward:
        non_ward = parts

    if len(non_ward) >= 2:
        raw_area = non_ward[-2]
        raw_muni = non_ward[-1]
        muni = _MUNICIPALITY_ALIASES.get(raw_muni.lower(), raw_muni[:100])
        return muni, raw_area[:100]

    only = non_ward[0]
    low_only = only.lower()
    for alias, normalized in _MUNICIPALITY_ALIASES.items():
        if alias in low_only:
            return normalized, only[:100]
    return "Other / Unspecified", only[:100]
