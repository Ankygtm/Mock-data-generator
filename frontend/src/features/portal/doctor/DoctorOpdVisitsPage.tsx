import { useMemo, useState } from "react";
import { EmptyState } from "../../../components/ui/StateViews";
import { StatusBadge } from "../../../components/ui/StatusBadge";
import { VisitDetailPanel } from "../../../components/ui/VisitDetailPanel";
import { STATIC_OPD_VISITS, STATIC_PATIENT_SUMMARIES } from "../../../lib/staticDemoData";
import type { OpdVisitDetailOut } from "../../../lib/types";
import { useAuth } from "../../auth/AuthContext";

export function DoctorOpdVisitsPage() {
  const { user } = useAuth();
  const doctorId = user?.doctor_id ?? 1;

  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [selectedVisitCode, setSelectedVisitCode] = useState<string | null>(null);

  const visits = useMemo(
    () =>
      STATIC_OPD_VISITS.filter((v) => {
        if (v.doctor_id !== doctorId) return false;
        if (statusFilter !== "all" && v.visit_status !== statusFilter) return false;
        return true;
      }),
    [doctorId, statusFilter]
  );

  const activeVisit: OpdVisitDetailOut | null =
    visits.find((v) => v.visit_code === selectedVisitCode) ?? visits[0] ?? null;

  const patientSummary = activeVisit
    ? STATIC_PATIENT_SUMMARIES[activeVisit.patient_code] ?? null
    : null;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Doctor OPD Visits</h1>
          <p className="mt-1 text-sm text-slate-600">
            Static sample OPD queue and patient longitudinal summaries.
          </p>
        </div>

        <select
          aria-label="Filter visits by status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
        >
          <option value="all">All Visits</option>
          <option value="pending">Pending Consultation</option>
          <option value="checked_in">Checked In</option>
          <option value="completed">Completed</option>
        </select>
      </div>

      {visits.length === 0 ? (
        <EmptyState title="No OPD visits found for this filter" />
      ) : (
        <div className="grid gap-5 lg:grid-cols-12">
          <div className="space-y-2 lg:col-span-4">
            {visits.map((v) => {
              const isSelected = activeVisit?.visit_code === v.visit_code;
              return (
                <button
                  key={v.visit_code}
                  type="button"
                  onClick={() => setSelectedVisitCode(v.visit_code)}
                  className={`w-full rounded-xl border p-3.5 text-left transition ${
                    isSelected
                      ? "border-brand-600 bg-brand-50/70"
                      : "border-slate-200 bg-white hover:border-slate-300"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-slate-900">
                      {v.patient_name}
                    </span>
                    <StatusBadge status={v.visit_status} />
                  </div>
                  <p className="mt-1 text-xs text-slate-500">
                    {v.visit_code} · {v.visit_date} ({v.patient_registration_type})
                  </p>
                </button>
              );
            })}
          </div>

          <div className="space-y-4 lg:col-span-8">
            {patientSummary ? (
              <div className="rounded-xl border border-slate-200 bg-white p-4 text-xs text-slate-700">
                <p className="font-semibold text-slate-900">
                  Patient Clinical Summary
                </p>
                <p className="mt-1">{patientSummary.summary_text}</p>
              </div>
            ) : null}

            {activeVisit ? <VisitDetailPanel visit={activeVisit} /> : null}
          </div>
        </div>
      )}
    </div>
  );
}
