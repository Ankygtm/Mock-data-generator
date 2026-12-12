# Task: Build a Synthetic Hospital OPD Data Generator for Agentic AI Demo

You are working on an existing hospital management / Agentic AI platform. Your task is to create a **reproducible mock hospital data generation script** that populates the existing database with realistic, interconnected synthetic hospital data.

This dataset will be used to demonstrate two AI agents:

1. External Patient Appointment Booking Agent.
2. Internal Hospital OPD Operations & Monitoring Agent.

## 1. First inspect the existing project

Before writing code:

- Inspect the existing database schema, tables, models, relationships and constraints.
- Identify the database technology, ORM, primary keys, foreign keys and existing enum/status definitions.
- Identify existing tables for patients, doctors, departments, appointments, schedules, medical history, consultations and billing.
- Reuse existing tables and models wherever possible.
- Do not create duplicate tables or modify existing migrations.
- Follow the existing project architecture and coding conventions.
- If required entities are missing, document them separately instead of silently modifying the production schema.

The script must work with the existing database architecture.

## 2. Generate synthetic hospital master data

Create realistic fictional records for:

### Departments
Include:
- General Medicine
- Cardiology
- Orthopedics
- Pediatrics
- Dermatology
- Gynecology
- ENT
- Neurology

Each department should have an ID, name, description and active status.

### Doctors

Generate approximately 24 doctors distributed across departments.

Include:
- Doctor ID
- Full name
- Department
- Specialization
- Qualification
- Years of experience
- Consultation fee
- Active status

Ensure every doctor belongs to a valid department.

### Patients

Generate approximately 180 fictional patients.

Include:
- Patient ID
- Full name
- Date of birth
- Gender
- Phone number
- Email
- Address
- Blood group
- Registration date
- Patient registration type (new/returning)

Use realistic Nepal-based names and locations, particularly Kathmandu Valley.

All contact details must be fictional and must not belong to real people.

## 3. Patient medical history

This is particularly important for the external appointment booking agent.

Generate interconnected medical history records.

Include:
- Patient ID
- Existing medical conditions
- Condition status (active/resolved/under monitoring)
- Severity
- Current medications
- Known allergies
- Previous diagnoses
- Previous consultations
- Medical history recorded date
- Relevant notes

Use varied fictional scenarios such as:
- Hypertension
- Type 2 diabetes
- Asthma
- Migraine
- Hypothyroidism
- GERD
- Seasonal allergies
- Osteoarthritis

Some patients should have multiple medical conditions, while others should have no significant medical history.

Ensure that medical history is linked to the correct patient.

Do not generate clinical recommendations or treat the synthetic records as medically validated.

## 4. Doctor schedules and appointment slots

Generate doctor schedules for at least 30 days of historical data and 14 days of future availability.

Each doctor should have:
- Working days
- OPD start and end times
- Morning and afternoon sessions where applicable
- Consultation slot duration
- Available slots
- Booked slots
- Unavailable slots

Use a configurable appointment duration, preferably 30 minutes.

Important:
- A doctor cannot have two appointments in the same time slot.
- Every appointment must belong to a valid doctor and department.
- The doctor must belong to the selected department.
- Cancelled appointments should release their slots.
- Future available slots must remain bookable.
- Saturday schedules may have reduced hours.

## 5. Appointment booking records

Generate approximately 800 appointment records distributed across historical and future dates.

Include:
- Appointment ID
- Patient ID
- Doctor ID
- Department ID
- Slot ID
- Appointment date
- Appointment time
- Reason for visit
- Booking status
- Booking channel
- Booking timestamp
- Confirmation status

Use varied statuses:

Historical:
- Completed
- Cancelled
- No-show

Future:
- Confirmed
- Pending confirmation
- Cancelled

Booking channels:
- Website
- Mobile application
- Call center
- Walk-in
- AI booking agent

Ensure all relationships and appointment statuses are logically consistent.

## 6. OPD consultation and visit records

For completed appointments, generate corresponding consultation records.

Include:
- Visit ID
- Appointment ID
- Patient ID
- Doctor ID
- Department ID
- Visit date
- Check-in time
- Consultation start time
- Consultation duration
- Visit type
- Consultation fee
- Visit status

Generate associated:
- Vital measurements
- Diagnosis records
- Prescription records
- Laboratory orders

Vitals should include:
- Systolic blood pressure
- Diastolic blood pressure
- Heart rate
- Body temperature
- SpO2
- Respiratory rate

Ensure that consultations are only created for completed appointments.

All diagnoses, prescriptions and vitals must be explicitly marked as synthetic demo records.

## 7. Support the external patient booking agent

The generated data must support the following demonstration workflow:

1. Patient explains their symptoms.
2. Agent identifies the likely appropriate department using predefined demo mappings.
3. Agent recommends an appropriate department and available doctor.
4. Agent checks the patient's existing medical history, allergies and medications when the patient is identified.
5. If the patient is new, the agent collects the required registration details.
6. Agent asks for preferred appointment date and time.
7. Agent retrieves available doctor slots.
8. Agent presents suitable available slots.
9. Patient selects a slot.
10. Agent summarizes patient, doctor, department and appointment details.
11. Patient confirms.
12. Agent creates the appointment and marks the selected slot as booked.
13. Agent records the booking timestamp and confirmation status.

The database must support this workflow without requiring fabricated records or hardcoded appointment availability.

## 8. Support the internal corporate OPD monitoring agent

Generate data that allows the internal AI agent to answer business and operational questions.

It should be possible to retrieve:

### Daily OPD performance
- Total appointments today.
- Total completed consultations.
- Total pending appointments.
- Total cancellations.
- Total no-shows.
- Total patients checked in.
- Total OPD revenue.

### Department performance
- Department-wise patient volume.
- Department-wise appointment distribution.
- Department-wise revenue.
- Department-wise cancellation rates.
- Department-wise no-show rates.
- Department-wise average waiting time.

### Doctor performance
- Doctor-wise appointment count.
- Completed consultations per doctor.
- Available versus booked slots.
- Doctor utilization.
- Average consultation duration.
- Doctor-wise revenue.

### Patient flow
- Patients waiting for consultation.
- Average waiting time.
- Longest waiting patients.
- Check-in versus consultation start time.
- Appointment delays.

### Historical analysis
- Daily OPD volume trends.
- Weekly and monthly appointment trends.
- Peak OPD hours.
- Department demand trends.
- New versus returning patients.
- Booking channel distribution.

Ensure generated timestamps and statuses support meaningful calculations.

## 9. Data quality and consistency requirements

These are mandatory:

- Every foreign key must reference an existing record.
- No duplicate doctor bookings for the same slot.
- Appointment and consultation statuses must be consistent.
- Cancelled appointments must not count as completed visits.
- No-show appointments must not have completed consultations.
- Every completed visit must have a valid appointment.
- Medical history must belong to the correct patient.
- Doctor and department relationships must be consistent.
- Historical records must have realistic timestamps.
- Future appointments must not have completed consultation records.
- Financial values must use NPR.
- Avoid null values in fields required by the existing database.

## 10. Implementation requirements

Create a dedicated, reusable mock-data generation script.

Requirements:

- Follow existing project conventions.
- Use existing models and database connection utilities.
- Use transactions where appropriate.
- Generate data in dependency order.
- Use configurable record counts.
- Use a fixed random seed for reproducibility.
- Support clearing previously generated demo records without touching real records.
- Mark generated records with a dedicated demo identifier or source marker if the schema supports it.
- Support rerunning the script without accidentally creating duplicate records.
- Include proper logging and error handling.
- Validate foreign keys and data consistency after insertion.

Suggested configuration:

- Patients: 180
- Doctors: 24
- Departments: 8
- Appointments: 800
- Historical data: 30 days
- Future availability: 14 days
- Slot duration: 30 minutes

## 11. Deliverables

Create:

1. A reusable mock data generation script.
2. A configuration file for record counts and date ranges.
3. A database validation function.
4. A cleanup function that only deletes generated demo records.
5. A README explaining how to execute the script.
6. An Excel export containing the generated records, with separate sheets for the major entities, if practical.

The Excel export should include:
- Departments
- Doctors
- Patients
- Medical history
- Doctor schedules
- Appointment slots
- Appointments
- OPD visits
- Vitals
- Diagnoses
- Prescriptions
- Lab orders

## 12. Final verification

After implementation:

- Execute the generator against the designated development/demo database only.
- Verify inserted record counts.
- Validate foreign key relationships.
- Verify appointment slot conflicts.
- Verify that completed appointments have corresponding visits.
- Verify that cancelled and no-show appointments are handled correctly.
- Verify that future slots remain available.
- Test representative queries needed by both AI agents.
- Report any unsupported requirements caused by missing database fields or relationships.

**Important restrictions:**

Do not modify production data.

Do not execute destructive database operations without explicit confirmation.

Do not invent a new schema before inspecting the existing one.

Prioritize clean architecture, realistic data relationships and reliable demo workflows over simply generating a large number of random records.

The final result should allow us to demonstrate an end-to-end hospital appointment booking workflow and a separate internal hospital operations monitoring agent using the same underlying dataset.