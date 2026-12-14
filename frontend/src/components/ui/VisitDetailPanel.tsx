import type { OpdVisitDetailOut } from "../../lib/types";
import { StatusBadge } from "./StatusBadge";

interface VisitDetailPanelProps {
  visit: OpdVisitDetailOut;
}

export function VisitDetailPanel({ visit }: VisitDetailPanelProps) {
  return (
    <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-base font-semibold text-slate-900">
              {visit.visit_code}
            </h3>
            <StatusBadge status={visit.visit_status} />
            <StatusBadge status={visit.visit_type} />
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Appointment {visit.appointment_code} · {visit.visit_date} at{" "}
            {visit.scheduled_time.slice(0, 5)}
          </p>
        </div>
        <div className="text-right text-xs text-slate-600">
          <p className="font-medium text-slate-900">{visit.patient_name}</p>
          <p>
            {visit.patient_code} ·{" "}
            <span className="capitalize">{visit.patient_registration_type}</span> patient
          </p>
        </div>
      </div>

      <div className="grid gap-3 text-sm sm:grid-cols-2">
        <div className="rounded-lg bg-slate-50 p-3">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
            Doctor & Department
          </p>
          <p className="mt-1 font-medium text-slate-900">{visit.doctor_name}</p>
          <p className="text-xs text-slate-600">{visit.department_name}</p>
        </div>
        <div className="rounded-lg bg-slate-50 p-3">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
            Linked Revenue ({visit.revenue.currency})
          </p>
          <p className="mt-1 font-semibold text-slate-900">
            NPR {visit.revenue.total_visit_revenue_npr.toLocaleString()}
          </p>
          <p className="text-xs text-slate-600">
            Consultation: {visit.revenue.consultation_fee_npr.toLocaleString()} + Tests:{" "}
            {visit.revenue.recommended_tests_fee_npr.toLocaleString()}
          </p>
        </div>
      </div>

      {(visit.chief_complaint ||
        visit.clinical_notes ||
        visit.examination_findings ||
        visit.vitals_summary ||
        visit.advice_and_precautions) && (
        <div className="space-y-2 rounded-lg border border-slate-100 bg-slate-50/70 p-3 text-sm">
          {visit.chief_complaint ? (
            <p>
              <span className="font-medium text-slate-700">Chief Complaint:</span>{" "}
              <span className="text-slate-600">{visit.chief_complaint}</span>
            </p>
          ) : null}
          {visit.vitals_summary ? (
            <p>
              <span className="font-medium text-slate-700">Vitals:</span>{" "}
              <span className="text-slate-600">{visit.vitals_summary}</span>
            </p>
          ) : null}
          {visit.examination_findings ? (
            <p>
              <span className="font-medium text-slate-700">Examination:</span>{" "}
              <span className="text-slate-600">{visit.examination_findings}</span>
            </p>
          ) : null}
          {visit.clinical_notes ? (
            <p>
              <span className="font-medium text-slate-700">Clinical Notes:</span>{" "}
              <span className="text-slate-600">{visit.clinical_notes}</span>
            </p>
          ) : null}
          {visit.advice_and_precautions ? (
            <p>
              <span className="font-medium text-slate-700">Advice:</span>{" "}
              <span className="text-slate-600">{visit.advice_and_precautions}</span>
            </p>
          ) : null}
          {visit.follow_up_date ? (
            <p>
              <span className="font-medium text-slate-700">Follow-up Date:</span>{" "}
              <span className="text-slate-600">{visit.follow_up_date}</span>
            </p>
          ) : null}
        </div>
      )}

      {visit.diagnoses.length > 0 ? (
        <div>
          <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            Diagnoses
          </h4>
          <ul className="space-y-1.5">
            {visit.diagnoses.map((d) => (
              <li
                key={d.diagnosis_code}
                className="flex items-center justify-between rounded-lg border border-slate-100 px-3 py-2 text-sm"
              >
                <span className="font-medium text-slate-800">
                  {d.diagnosis_name}{" "}
                  <span className="text-xs font-normal text-slate-500">
                    ({d.icd10_code})
                  </span>
                </span>
                <span className="text-xs capitalize text-slate-500">
                  {d.diagnosis_type} · {d.severity}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {visit.prescriptions.length > 0 ? (
        <div>
          <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            Digital Prescriptions
          </h4>
          <ul className="space-y-2">
            {visit.prescriptions.map((rx) => (
              <li
                key={rx.prescription_code}
                className="rounded-lg border border-slate-100 px-3 py-2 text-sm"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium text-slate-900">
                    {rx.medication_name} — {rx.dosage}
                  </span>
                  <span className="text-xs text-slate-500">
                    {rx.frequency} · {rx.route}
                    {rx.timing ? ` · ${rx.timing}` : ""} · {rx.duration_days} days
                  </span>
                </div>
                {rx.instructions ? (
                  <p className="mt-1 text-xs text-slate-600">{rx.instructions}</p>
                ) : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {visit.recommended_tests.length > 0 ? (
        <div>
          <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            Recommended Lab Tests
          </h4>
          <ul className="space-y-1.5">
            {visit.recommended_tests.map((test) => (
              <li
                key={test.lab_order_code}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-100 px-3 py-2 text-sm"
              >
                <div>
                  <span className="font-medium text-slate-800">{test.test_name}</span>
                  <span className="ml-2 text-xs text-slate-500">
                    ({test.test_category})
                  </span>
                  {test.sample_id && test.report_access_password ? (
                    <p className="text-xs text-slate-500">
                      Sample ID: <code className="text-slate-700">{test.sample_id}</code>{" "}
                      · PIN:{" "}
                      <code className="text-slate-700">{test.report_access_password}</code>
                    </p>
                  ) : null}
                </div>
                <span className="text-xs font-medium text-slate-700">
                  NPR {test.test_fee_npr.toLocaleString()}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
