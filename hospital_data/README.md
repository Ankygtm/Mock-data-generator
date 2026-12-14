# Synthetic Hospital OPD Data Generator

A reproducible, normalized synthetic Hospital Outpatient Department (OPD) data generator designed for demonstrating:

1. **External Patient Appointment Booking Agent** (symptom-to-department triage, patient medical history/allergy/medication lookup, doctor slot discovery, appointment booking & confirmation).
2. **Internal Hospital OPD Operations & Monitoring Agent** (daily OPD performance, department/doctor utilization & NPR revenue, patient waiting queues, cancellation/no-show rates, and historical trends).

All generated records are strictly fictional (Kathmandu Valley locations, synthetic `+977-98000-0XXXX` phone numbers, `.example` emails, and `[SYNTHETIC DEMO RECORD]` clinical tags) and isolated via a `data_source` marker.

---

## 1. Project Layout (Shared Connection Config vs. Domain Config)

General database connection credentials live at the **project root** so future mock-data domains can share them, while `hospital_data/config.py` defines only the **hospital domain database name** (`DATABASE_NAME`) and generator settings:

```text
mock_data_generator/
├── .env.example              # Shared Laravel-style DB server credentials
├── pyproject.toml            # Shared Python dependencies (uv)
├── db_config.py              # Shared Laravel-style DATABASE_CONFIG, aliases, URL builder
├── db_connection.py          # Shared SQLAlchemy engine factory, prod guard, session_scope
└── hospital_data/
    ├── __init__.py
    ├── config.py             # Domain-only: DATABASE_NAME ("hospital_opd_demo") & GeneratorConfig
    ├── database.py           # Thin adapter passing hospital DB name to root db_connection
    ├── models.py             # 14 normalized SQLAlchemy 2.0 models (incl. health_packages)
    ├── api/                  # FastAPI External Patient Booking & Portal APIs
    │   ├── __init__.py
    │   ├── app.py            # FastAPI routes (triage, slots, patients, booking, PDF, lab reports)
    │   ├── schemas.py        # Pydantic v2 request/response models
    │   └── pdf_confirmation.py # Printable OPD appointment confirmation PDF generator
    ├── tests/
    │   └── test_api.py       # End-to-end FastAPI workflow tests
    ├── scraper.py            # Headless Chrome scraper for https://www.nepalmediciti.com/
    ├── generate_rag_pdf.py   # Structured Q&A RAG PDF builder (nepal_mediciti_rag_qa.pdf)
    ├── seed_data.py          # Nepal/Kathmandu Valley names, locations, clinical catalogs
    ├── cleanup.py            # Safe demo-only cleanup (deletes only matching data_source rows)
    ├── validator.py          # 14 consistency/FK checks + AI agent smoke queries
    ├── generate_mock_data.py # Main CLI & deterministic generation pipeline
    └── README.md             # This guide
```

---

## 2. Setup (uv + pyproject.toml)

Sync dependencies from the project root using `uv`:

```bash
# Install all shared dependencies (pgsql, mysql, sqlite)
uv sync

# Optional: include SQL Server (sqlsrv) driver
uv sync --extra sqlsrv
```

Run commands via `uv run` (or activate `.venv/bin/activate`):

```bash
uv run python -m hospital_data.generate_mock_data
```

---

## 3. Laravel-Style Database Configuration

Copy the root `.env.example` to `.env` in the project root and set your database server credentials:

```bash
cp .env.example .env
```

`db_config.py` exposes a Laravel-style `DATABASE_CONFIG` dictionary and supports switching engines via `DB_CONNECTION` (in root `.env`) or `--connection` (on the CLI):

| `DB_CONNECTION` | Aliases | SQLAlchemy Driver | Default Port |
| --- | --- | --- | --- |
| `pgsql` | `postgres`, `postgresql` | `postgresql+psycopg2` | `5432` |
| `mysql` | `mariadb`, `sql` | `mysql+pymysql` | `3306` |
| `sqlite` | `sqlite3` | `sqlite` | file (`hospital_data/hospital_opd_demo.db`) |
| `sqlsrv` | `mssql` | `mssql+pyodbc` | `1433` |

### Shared `.env` Example (Project Root)

```env
DB_CONNECTION=pgsql
DB_HOST=127.0.0.1
DB_USERNAME=postgres
DB_PASSWORD=your_password
DB_SCHEMA=public

# Optional per-driver overrides so switching DB_CONNECTION requires no credential edits
# PGSQL_PORT=5432
# MYSQL_HOST=127.0.0.1
# MYSQL_PORT=3306
# MYSQL_USERNAME=root
# MYSQL_PASSWORD=your_mysql_password

# Hospital domain database name (defined in hospital_data/config.py)
HOSPITAL_DB_NAME=hospital_opd_demo
```

> **Production Safety Guard:** The shared `db_connection.py` refuses to run if the target database name or URL path contains `prod` or `production`, unless `--allow-prod-name` (or `DEMO_ALLOW_PRODUCTION_DB=true`) is explicitly supplied.

---

## 4. Reusing Connection Config in Future Mock-Data Domains

When adding another mock-data package (e.g., `ecommerce_data/config.py`), define only the domain database name and call the shared root modules:

```python
from db_config import get_connection_config, build_database_url
from db_connection import get_engine, session_scope

DATABASE_NAME = "ecommerce_demo"
engine = get_engine(connection_name="mysql", database=DATABASE_NAME)
```

Every domain shares `DB_HOST`, `DB_PORT`, `DB_USERNAME`, `DB_PASSWORD`, and driver settings from root `db_config.py` / `.env` while writing to its own database.

---

## 5. Usage

### Generate full demo dataset + validate

```bash
uv run python -m hospital_data.generate_mock_data
```

### Switch connection or override domain database name on the fly

```bash
python3 -m hospital_data.generate_mock_data --connection pgsql
python3 -m hospital_data.generate_mock_data --connection mysql
python3 -m hospital_data.generate_mock_data --connection sqlite
python3 -m hospital_data.generate_mock_data --connection pgsql --database custom_hospital_demo
```

### Regenerate cleanly (`--refresh`)

Deletes only previously generated demo rows (`data_source = DEMO_SYNTHETIC_HOSPITAL_OPD`) in child-to-parent order, then generates a fresh dataset with the configured seed:

```bash
python3 -m hospital_data.generate_mock_data --refresh --verbose
```

### Customize counts, seed, slot duration, or reference date

```bash
python3 -m hospital_data.generate_mock_data \
  --connection pgsql \
  --seed 42 \
  --patients 180 \
  --doctors 24 \
  --appointments 800 \
  --historical-days 30 \
  --future-days 14 \
  --slot-duration 30 \
  --reference-date 2026-12-11
```

### Validate existing demo data only

```bash
python3 -m hospital_data.generate_mock_data --validate-only --verbose
# or directly:
python3 -m hospital_data.validator --connection pgsql
```

### Scrape Nepal Mediciti public data & build Q&A RAG PDF

```bash
# 1. Scrape public departments, doctors, health packages & info pages via headless Chrome
uv run python -m hospital_data.scraper

# 2. Generate structured Q&A RAG knowledge-base PDF (hospital_data/output/nepal_mediciti_rag_qa.pdf)
uv run python -m hospital_data.generate_rag_pdf
```

### Clean up demo records only (preserves any non-demo rows)

```bash
# Preview counts without deleting
python3 -m hospital_data.cleanup --connection pgsql --dry-run

# Delete only rows where data_source = DEMO_SYNTHETIC_HOSPITAL_OPD
python3 -m hospital_data.generate_mock_data --cleanup --yes
```

---

## 6. Normalized Schema

The generator creates 14 normalized tables idempotently (`CREATE TABLE IF NOT EXISTS`), all tagged with `data_source`:

1. `departments`
2. `doctors` (includes `designation`, `biography`, `clinical_interests`, `languages_spoken`, `profile_url`)
3. `patients`
4. `patient_medical_histories`
5. `doctor_schedules`
6. `appointment_slots`
7. `appointments`
8. `opd_visits`
9. `visit_vitals`
10. `diagnoses`
11. `prescriptions`
12. `lab_orders` (includes `sample_id` SID, `report_access_password`, `bill_receipt_number` for online report lookup)
13. `symptom_department_mappings`
14. `health_packages` (includes `included_tests`, `price_npr`, `original_price_npr`, `savings_npr`)

---

## 7. Representative AI Agent Queries

### External Patient Appointment Booking Agent

- **Symptom -> Department routing:**
  ```sql
  SELECT s.symptom_keyword, d.id AS department_id, d.name AS department_name
  FROM symptom_department_mappings s
  JOIN departments d ON d.id = s.department_id
  WHERE LOWER(s.symptom_keyword) LIKE '%chest pain%'
  ORDER BY s.priority_weight DESC;
  ```
- **Check patient allergies, medications & active conditions:**
  ```sql
  SELECT p.patient_code, p.full_name, h.condition_name, h.condition_status,
         h.current_medications, h.known_allergies
  FROM patients p
  LEFT JOIN patient_medical_histories h ON h.patient_id = p.id
  WHERE p.phone_number = '+977-98000-00001';
  ```
- **Retrieve bookable future slots for a department:**
  ```sql
  SELECT sl.id AS slot_id, doc.full_name, doc.consultation_fee_npr,
         sl.slot_date, sl.start_time, sl.end_time
  FROM appointment_slots sl
  JOIN doctors doc ON doc.id = sl.doctor_id
  JOIN departments dept ON dept.id = sl.department_id
  WHERE dept.name = 'Cardiology'
    AND sl.slot_date > CURRENT_DATE
    AND sl.status = 'available'
  ORDER BY sl.slot_date, sl.start_time;
  ```

- **Retrieve patient lab report using SID (sample number) & password:**
  ```sql
  SELECT lo.sample_id, lo.bill_receipt_number, lo.test_name,
         lo.order_status, lo.result_summary, p.full_name AS patient_name
  FROM lab_orders lo
  JOIN patients p ON p.id = lo.patient_id
  WHERE lo.sample_id = 'SID-2026-00001'
    AND lo.report_access_password = 'NMC-123456';
  ```

### Internal Hospital OPD Monitoring Agent

- **Daily OPD performance & revenue (NPR):**
  ```sql
  SELECT
      COUNT(*) AS total_appointments,
      SUM(CASE WHEN booking_status = 'completed' THEN 1 ELSE 0 END) AS completed,
      SUM(CASE WHEN booking_status = 'checked_in' THEN 1 ELSE 0 END) AS checked_in_waiting,
      SUM(CASE WHEN booking_status IN ('confirmed', 'pending_confirmation') THEN 1 ELSE 0 END) AS pending,
      SUM(CASE WHEN booking_status = 'cancelled' THEN 1 ELSE 0 END) AS cancelled,
      SUM(CASE WHEN booking_status = 'no_show' THEN 1 ELSE 0 END) AS no_shows
  FROM appointments
  WHERE appointment_date = CURRENT_DATE;
  ```
- **Department-wise revenue, volume & average waiting time:**
  ```sql
  SELECT d.name AS department,
         COUNT(v.id) AS completed_visits,
         SUM(v.consultation_fee_npr) AS revenue_npr,
         ROUND(AVG(v.waiting_time_minutes), 1) AS avg_wait_minutes
  FROM opd_visits v
  JOIN departments d ON d.id = v.department_id
  GROUP BY d.name
  ORDER BY revenue_npr DESC;
  ```
- **Doctor utilization (booked vs available slots):**
  ```sql
  SELECT doc.full_name,
         SUM(CASE WHEN sl.status = 'booked' THEN 1 ELSE 0 END) AS booked_slots,
         SUM(CASE WHEN sl.status = 'available' THEN 1 ELSE 0 END) AS available_slots
  FROM appointment_slots sl
  JOIN doctors doc ON doc.id = sl.doctor_id
  GROUP BY doc.id, doc.full_name
  ORDER BY booked_slots DESC;
  ```

---

## 8. FastAPI Service (External Patient Booking & Portal APIs)

Start the FastAPI server from the project root:

```bash
uv run uvicorn hospital_data.api.app:app --reload --port 8000
```

Interactive OpenAPI docs are available at `http://127.0.0.1:8000/docs`.

### Workflow Endpoints

| Step | Method & Endpoint | Purpose |
| --- | --- | --- |
| Health | `GET /api/v1/health` | Database connectivity & active connection check |
| 1–2 | `POST /api/v1/triage/recommend` | Symptom triage, department preference, or doctor lookup returning `recommended_department`, ranked `recommended_departments`, `available_departments` (all bookable departments so the user can choose), and `recommended_doctors` (non-diagnostic) |
| 3 | `GET /api/v1/departments`, `GET /api/v1/departments/{id}/slots` | Department list & department-wise slot availability (available slots deduplicated per unique time range and assigned to the least-occupied active doctor on each date) |
| 3 | `GET /api/v1/doctors`, `GET /api/v1/doctors/{id}`, `GET /api/v1/doctors/{id}/slots` | Doctor profiles, schedules, & doctor-wise slot availability |
| 4 | `POST /api/v1/patients/lookup`, `GET /api/v1/patients/{id}` | Existing patient lookup (requires `phone_number` + `date_of_birth`/`dob`) with medical histories, allergies & medications; returns `required_registration_fields` when `exists=false` |
| 4 | `POST /api/v1/patients` | New patient registration enforcing required non-placeholder basic info (`full_name`, `date_of_birth`, `gender`, `phone_number`, `address`), optional `email`, and baseline medical history |
| 5 | `POST /api/v1/appointments/preview` | Final booking review summary before confirmation (auto-selects least-used doctor on target date when doctor/department/slot omitted) |
| 6 | `POST /api/v1/appointments` | Atomic slot reservation, appointment creation & confirmation PDF generation (supports auto-assigning least-used doctor when omitted) |
| Lookup | `GET /api/v1/appointments`, `GET /api/v1/appointments/{code}` | Retrieve appointment details by `appointment_code` (with `ticket_download_url`) or list all upcoming active appointments by `patient_code` (at least one of `appointment_code` or `patient_code` is required) |
| 6 | `GET /api/v1/appointments/{code}/confirmation.pdf` | Downloadable appointment confirmation PDF |
| Update | `PATCH /api/v1/appointments/{code}` | Update reason/channel or reschedule slot/doctor/department (atomically swaps slots & regenerates PDF) |
| Cancel | `POST /api/v1/appointments/{code}/cancel` | Cancel appointment & release slot back to `available` |
| Portal | `GET /api/v1/health-packages`, `POST /api/v1/lab-reports/lookup` | Wellness packages & SID + password online lab report lookup |

---

## 9. Disclaimer

All patient identities, doctor names, contacts, medical histories, vitals, diagnoses, prescriptions, and lab orders generated by this package are **synthetic demonstration records** (`is_synthetic = true` / `[SYNTHETIC DEMO RECORD]`) and must never be treated as clinically validated medical records or used in production patient care.
