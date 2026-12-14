export type UserType = "stakeholder" | "doctor" | "customer";

export interface UserOut {
  id: number;
  user_code: string;
  name: string;
  username: string;
  email: string;
  user_type: UserType;
  doctor_id: number | null;
  doctor_code: string | null;
  doctor_name: string | null;
  department_id: number | null;
  department_name: string | null;
  patient_id: number | null;
  patient_code: string | null;
  is_active: boolean;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: UserOut;
}

export interface AuthLoginPayload {
  identifier: string;
  password: string;
  expected_user_type?: UserType;
}

export interface AuthRegisterPayload {
  name: string;
  username: string;
  email: string;
  password: string;
  user_type: UserType;
  phone_number?: string;
  date_of_birth?: string;
  gender?: "male" | "female" | "other";
  address?: string;
}

export interface DepartmentOut {
  id: number;
  department_code: string;
  name: string;
  description: string;
  is_active: boolean;
  active_doctor_count: number;
  available_future_slots: number;
}

export interface DepartmentListResponse {
  total: number;
  items: DepartmentOut[];
}

export interface DoctorSummaryOut {
  id: number;
  doctor_code: string;
  full_name: string;
  department_id: number;
  department_name: string;
  designation: string | null;
  specialization: string;
  qualification: string;
  years_of_experience: number;
  consultation_fee_npr: number;
  currency: string;
  is_active: boolean;
  languages_spoken: string | null;
}

export interface DoctorListResponse {
  total: number;
  items: DoctorSummaryOut[];
}

export interface SlotOut {
  id: number;
  slot_code: string;
  doctor_id: number;
  doctor_name: string;
  department_id: number;
  department_name: string;
  slot_date: string;
  start_time: string;
  end_time: string;
  session_type: string;
  slot_duration_minutes: number;
  status: string;
}

export interface DepartmentSlotsResponse {
  department: DepartmentOut;
  summary: {
    total_available_slots: number;
    earliest_slot_date: string | null;
    earliest_slot_time: string | null;
  };
  slots: SlotOut[];
}

export interface PatientOut {
  id: number;
  patient_code: string;
  full_name: string;
  date_of_birth: string;
  gender: "male" | "female" | "other";
  phone_number: string;
  email: string | null;
  address: string;
  municipality: string | null;
  location_area: string | null;
  blood_group: string;
  registration_date: string;
  registration_type: "new" | "returning";
}

export interface PatientLookupResponse {
  exists: boolean;
  patient: PatientOut | null;
  allergy_summary: string[];
  medication_summary: string[];
  next_action: string;
  message: string;
}

export interface PatientCreatePayload {
  full_name: string;
  date_of_birth: string;
  gender: "male" | "female" | "other";
  phone_number: string;
  email?: string;
  address: string;
  blood_group?: string;
}

export interface AppointmentCreatePayload {
  patient_id: number;
  slot_id?: number;
  doctor_id?: number;
  department_id?: number;
  reason_for_visit: string;
  booking_channel: "website" | "mobile_app" | "call_center" | "walk_in" | "ai_booking_agent";
  confirmed: boolean;
}

export interface AppointmentConfirmationResponse {
  appointment_id: number;
  appointment_code: string;
  booking_status: string;
  confirmation_status: string;
  booking_channel: string;
  booking_timestamp: string;
  patient: PatientOut;
  department: DepartmentOut;
  doctor: DoctorSummaryOut;
  slot_id: number;
  appointment_date: string;
  appointment_time: string;
  slot_end_time: string;
  slot_duration_minutes: number;
  consultation_fee_npr: number;
  currency: string;
  reason_for_visit: string;
  visit_code: string | null;
  visit_status: string | null;
  tables_updated: string[];
  message: string;
}

export interface HealthPackageOut {
  id: number;
  package_code: string;
  name: string;
  description: string;
  included_tests: string | null;
  price_npr: number;
  original_price_npr: number | null;
  savings_npr: number | null;
  currency: string;
  source_url: string | null;
}

export interface HealthPackageListResponse {
  total: number;
  items: HealthPackageOut[];
}

export interface LabReportOut {
  lab_order_code: string;
  sample_id: string;
  bill_receipt_number: string | null;
  patient_code: string;
  patient_name: string;
  doctor_name: string;
  test_name: string;
  test_category: string;
  order_status: string;
  ordered_at: string;
  result_summary: string | null;
}

export interface DiagnosisOut {
  diagnosis_code: string;
  icd10_code: string;
  diagnosis_name: string;
  diagnosis_type: string;
  severity: string;
  notes: string;
  diagnosed_at: string;
}

export interface PrescriptionOut {
  prescription_code: string;
  medication_name: string;
  dosage: string;
  frequency: string;
  route: string;
  timing: string | null;
  duration_days: number;
  instructions: string;
  prescribed_at: string;
  doctor_name: string | null;
  visit_code: string | null;
  visit_date: string | null;
}

export interface RecommendedTestOut {
  lab_order_code: string;
  sample_id: string | null;
  bill_receipt_number: string | null;
  report_access_password: string | null;
  test_name: string;
  test_category: string;
  priority: string;
  order_status: string;
  test_fee_npr: number;
  currency: string;
  ordered_at: string;
  result_summary: string | null;
}

export interface OpdVisitRevenueOut {
  consultation_fee_npr: number;
  recommended_tests_fee_npr: number;
  total_visit_revenue_npr: number;
  currency: string;
}

export interface OpdVisitDetailOut {
  visit_id: number;
  visit_code: string;
  appointment_id: number;
  appointment_code: string;
  patient_id: number;
  patient_code: string;
  patient_name: string;
  patient_registration_type: string;
  doctor_id: number;
  doctor_name: string;
  department_id: number;
  department_name: string;
  visit_date: string;
  scheduled_time: string;
  visit_type: string;
  visit_status: string;
  chief_complaint: string | null;
  clinical_notes: string | null;
  examination_findings: string | null;
  vitals_summary: string | null;
  advice_and_precautions: string | null;
  follow_up_date: string | null;
  diagnoses: DiagnosisOut[];
  prescriptions: PrescriptionOut[];
  recommended_tests: RecommendedTestOut[];
  revenue: OpdVisitRevenueOut;
  tables_updated: string[];
}

export interface OpdVisitListResponse {
  total: number;
  items: OpdVisitDetailOut[];
}

export interface PatientClinicalSummaryResponse {
  patient: PatientOut;
  total_visits: number;
  completed_visits: number;
  pending_visits: number;
  known_allergies: string[];
  active_conditions: string[];
  current_medications: string[];
  last_visit: OpdVisitDetailOut | null;
  visit_history: OpdVisitDetailOut[];
  summary_text: string;
}

export interface PatientPrescriptionsResponse {
  patient: PatientOut;
  total_visits: number;
  total_prescriptions: number;
  visits: OpdVisitDetailOut[];
}

export interface OpdVisitConfirmPayload {
  doctor_id?: number;
  chief_complaint?: string;
  clinical_notes?: string;
  examination_findings?: string;
  vitals_summary?: string;
  advice_and_precautions?: string;
  follow_up_date?: string;
  known_allergies?: string;
  diagnoses: Array<{
    diagnosis_name: string;
    icd10_code: string;
    diagnosis_type: "primary" | "secondary";
    severity: "mild" | "moderate" | "severe";
    notes?: string;
  }>;
  prescriptions: Array<{
    medication_name: string;
    dosage: string;
    frequency: string;
    route: string;
    timing?: string;
    duration_days: number;
    instructions?: string;
  }>;
  recommended_tests: Array<{
    test_name: string;
    test_category: string;
    priority: "routine" | "urgent";
    test_fee_npr: number;
    notes?: string;
  }>;
  consultation_duration_minutes?: number;
}

export interface DepartmentOpdStatsOut {
  department_id: number;
  department_name: string;
  total_visits: number;
  completed_visits: number;
  pending_visits: number;
  cancelled_visits: number;
  completed_consultation_revenue_npr: number;
  recommended_tests_revenue_npr: number;
  total_revenue_npr: number;
}

export interface DiseaseIntelligenceItemOut {
  disease_name: string;
  icd10_code: string | null;
  case_count: number;
  unique_patients: number;
  share_pct: number;
  top_department: string | null;
}

export interface LocationMunicipalityStatsOut {
  municipality: string;
  unique_patients: number;
  total_opd_visits: number;
  share_pct: number;
}

export interface PatientIntelligenceResponse {
  date_range: {
    start_date: string;
    end_date: string;
    scope: string;
    label: string;
  };
  opd_visits: {
    total_opd_visits: number;
    completed_opd_visits: number;
    pending_opd_visits: number;
    checked_in_opd_visits: number;
    cancelled_opd_visits: number;
    no_show_opd_visits: number;
    by_department: DepartmentOpdStatsOut[];
  };
  revenue: {
    completed_consultation_revenue_npr: number;
    recommended_tests_revenue_npr: number;
    total_realized_revenue_npr: number;
    projected_pending_consultation_revenue_npr: number;
    total_recommended_tests_ordered: number;
    currency: string;
  };
  returning_patients: {
    total_unique_patients_visited: number;
    total_returning_patients: number;
    total_new_patients: number;
    returning_patient_rate_pct: number;
    repeat_visits_within_range: number;
  };
  most_common_disease: DiseaseIntelligenceItemOut | null;
  top_diseases: DiseaseIntelligenceItemOut[];
  prescription_summary: {
    total_prescriptions_issued: number;
    unique_medications_prescribed: number;
    top_prescribed_medications: Array<{
      medication_name: string;
      count: number;
      unique_patients: number;
    }>;
  };
  recommended_tests_summary: {
    total_tests_recommended: number;
    total_tests_revenue_npr: number;
    top_recommended_tests: Array<{
      test_name: string;
      test_category: string;
      count: number;
      total_revenue_npr: number;
    }>;
  };
  location_wise_patients: {
    by_municipality: LocationMunicipalityStatsOut[];
    by_area: Array<{
      location_area: string;
      municipality: string;
      unique_patients: number;
      total_opd_visits: number;
    }>;
    top_location: string | null;
  };
}
