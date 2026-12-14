import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { EmptyState, ErrorState, LoadingState } from "../../../components/ui/StateViews";
import { StatusBadge } from "../../../components/ui/StatusBadge";
import { VisitDetailPanel } from "../../../components/ui/VisitDetailPanel";
import { hospitalApi } from "../../../lib/api";
import type { OpdVisitDetailOut } from "../../../lib/types";
import { useAuth } from "../../auth/AuthContext";
import { DoctorConsultationForm } from "./DoctorConsultationForm";

export function DoctorOpdVisitsPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const doctorId = user?.doctor_id ?? undefined;

  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [selectedVisitCode, setSelectedVisitCode] = useState<string | null>(null);

  const visitsQuery = useQuery({
    queryKey: ["doctor-opd-visits", doctorId, statusFilter],
    queryFn: () =>
      hospitalApi.listOpdVisits({
        doctor_id: doctorId,
        visit_status: statusFilter === "all" ? undefined : statusFilter,
        limit: 40,
      }),
    enabled: Boolean(doctorId),
  });

  const visits = visitsQuery.data?.items ?? [];
  const activeVisit: OpdVisitDetailOut | null =
    visits.find((v) => v.visit_code === selectedVisitCode) ?? visits[0] ?? null;

  const summaryQuery = useQuery({
    queryKey: ["doctor-patient-summary", activeVisit?.patient_code],
    queryFn: () =>
      hospitalApi.getPatientClinicalSummary(activeVisit?.patient_code ?? ""),
    enabled: Boolean(activeVisit?.patient_code),
  });

  const handleVisitConfirmed = (updated: OpdVisitDetailOut) => {
    setSelectedVisitCode(updated.visit_code);
    void queryClient.invalidateQueries({ queryKey: ["doctor-opd-visits"] });
    void queryClient.invalidateQueries({ queryKey: ["doctor-overview-visits"] });
    void queryClient.invalidateQueries({
      queryKey: ["doctor-patient-summary", updated.patient_code],
    });
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Doctor OPD Visits</h1>
          <p className="mt-1 text-sm text-slate-600">
            Review patient longitudinal history and confirm pending visits with digital
            prescriptions & tests.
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

      {visitsQuery.isLoading ? <LoadingState message="Loading OPD queue..." /> : null}
      {visitsQuery.isError ? (
        <ErrorState
          message={visitsQuery.error.message}
          onRetry={() => visitsQuery.refetch()}
        />
      ) : null}
      {!visitsQuery.isLoading && !visitsQuery.isError && visits.length === 0 ? (
        <EmptyState title="No OPD visits found for this filter" />
      ) : null}

      {visits.length > 0 ? (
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
            {summaryQuery.data ? (
              <div className="rounded-xl border border-slate-200 bg-white p-4 text-xs text-slate-700">
                <p className="font-semibold text-slate-900">
                  Pre-Visit Patient Clinical Summary
                </p>
                <p className="mt-1">{summaryQuery.data.summary_text}</p>
              </div>
            ) : null}

            {activeVisit ? (
              activeVisit.visit_status === "pending" ||
              activeVisit.visit_status === "checked_in" ? (
                <DoctorConsultationForm
                  key={activeVisit.visit_code}
                  visit={activeVisit}
                  onConfirmed={handleVisitConfirmed}
                />
              ) : (
                <VisitDetailPanel visit={activeVisit} />
              )
            ) : null}
          </div>
        </div>
      ) : null}
    </div>
  );
}
