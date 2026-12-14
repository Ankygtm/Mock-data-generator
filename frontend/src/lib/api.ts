import type {
  AppointmentConfirmationResponse,
  AppointmentCreatePayload,
  AuthLoginPayload,
  AuthRegisterPayload,
  AuthResponse,
  DepartmentListResponse,
  DepartmentSlotsResponse,
  DoctorListResponse,
  HealthPackageListResponse,
  LabReportOut,
  OpdVisitConfirmPayload,
  OpdVisitDetailOut,
  OpdVisitListResponse,
  PatientClinicalSummaryResponse,
  PatientCreatePayload,
  PatientIntelligenceResponse,
  PatientLookupResponse,
  PatientPrescriptionsResponse,
  UserOut,
} from "./types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/+$/, "") ?? "";

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function buildQuery(params: Record<string, string | number | boolean | undefined>): string {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== "") {
      qs.set(k, String(v));
    }
  }
  const str = qs.toString();
  return str ? `?${str}` : "";
}

async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const data = (await res.json()) as { detail?: unknown };
      if (typeof data.detail === "string") {
        message = data.detail;
      } else if (Array.isArray(data.detail) && data.detail.length > 0) {
        const first = data.detail[0] as { msg?: string };
        if (first?.msg) {
          message = first.msg;
        }
      }
    } catch {
      // keep default status message
    }
    throw new ApiError(res.status, message);
  }

  return (await res.json()) as T;
}

export const hospitalApi = {
  // Auth
  login: (payload: AuthLoginPayload) =>
    apiFetch<AuthResponse>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  register: (payload: AuthRegisterPayload) =>
    apiFetch<AuthResponse>("/api/v1/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  me: (token: string) => apiFetch<UserOut>("/api/v1/auth/me", {}, token),

  // Public & Booking
  listDepartments: () =>
    apiFetch<DepartmentListResponse>("/api/v1/departments?limit=100"),

  listDoctors: (departmentId?: number) =>
    apiFetch<DoctorListResponse>(
      `/api/v1/doctors${buildQuery({ department_id: departmentId, limit: 100 })}`
    ),

  getDepartmentSlots: (departmentId: number, doctorId?: number) =>
    apiFetch<DepartmentSlotsResponse>(
      `/api/v1/departments/${departmentId}/slots${buildQuery({ doctor_id: doctorId, limit: 30 })}`
    ),

  createPatient: (payload: PatientCreatePayload) =>
    apiFetch<PatientLookupResponse>("/api/v1/patients", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  lookupPatient: (phoneNumber: string, dateOfBirth: string) =>
    apiFetch<PatientLookupResponse>("/api/v1/patients/lookup", {
      method: "POST",
      body: JSON.stringify({ phone_number: phoneNumber, date_of_birth: dateOfBirth }),
    }),

  createAppointment: (payload: AppointmentCreatePayload) =>
    apiFetch<AppointmentConfirmationResponse>("/api/v1/appointments", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listHealthPackages: () =>
    apiFetch<HealthPackageListResponse>("/api/v1/health-packages?limit=50"),

  lookupLabReport: (sampleId: string, password: string) =>
    apiFetch<LabReportOut>("/api/v1/lab-reports/lookup", {
      method: "POST",
      body: JSON.stringify({ sample_id: sampleId, password }),
    }),

  // Patient & Doctor Clinical Storyline
  listOpdVisits: (params: {
    doctor_id?: number;
    patient_id?: number;
    department_id?: number;
    visit_status?: string;
    search?: string;
    limit?: number;
  }) => apiFetch<OpdVisitListResponse>(`/api/v1/opd-visits${buildQuery(params)}`),

  getOpdVisitDetail: (visitCode: string) =>
    apiFetch<OpdVisitDetailOut>(`/api/v1/opd-visits/${encodeURIComponent(visitCode)}`),

  getPatientClinicalSummary: (patientIdentifier: string) =>
    apiFetch<PatientClinicalSummaryResponse>(
      `/api/v1/patients/${encodeURIComponent(patientIdentifier)}/clinical-summary`
    ),

  getPatientPrescriptions: (patientIdentifier: string) =>
    apiFetch<PatientPrescriptionsResponse>(
      `/api/v1/patients/${encodeURIComponent(patientIdentifier)}/prescriptions`
    ),

  confirmOpdVisit: (appointmentCode: string, payload: OpdVisitConfirmPayload) =>
    apiFetch<OpdVisitDetailOut>(
      `/api/v1/appointments/${encodeURIComponent(appointmentCode)}/confirm-visit`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),

  // Stakeholder Analytics
  getPatientIntelligence: (params: {
    scope?: "this_month" | "date_range" | "all_time";
    start_date?: string;
    end_date?: string;
  }) =>
    apiFetch<PatientIntelligenceResponse>(
      `/api/v1/analytics/patient-intelligence${buildQuery(params)}`
    ),
};
