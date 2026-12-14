import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ClipboardCheck, Clock, Stethoscope } from "lucide-react";
import { ErrorState, LoadingState } from "../../../components/ui/StateViews";
import { hospitalApi } from "../../../lib/api";
import { useAuth } from "../../auth/AuthContext";

export function DoctorOverviewPage() {
  const { user } = useAuth();
  const doctorId = user?.doctor_id ?? undefined;

  const visitsQuery = useQuery({
    queryKey: ["doctor-overview-visits", doctorId],
    queryFn: () => hospitalApi.listOpdVisits({ doctor_id: doctorId, limit: 100 }),
    enabled: Boolean(doctorId),
  });

  const visits = visitsQuery.data?.items ?? [];
  const pendingCount = visits.filter(
    (v) => v.visit_status === "pending" || v.visit_status === "checked_in"
  ).length;
  const completedCount = visits.filter((v) => v.visit_status === "completed").length;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Doctor Workspace Overview</h1>
        <p className="mt-1 text-sm text-slate-600">
          Basic clinician summary, department assignment, and OPD visit queue.
        </p>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-50 text-brand-700">
              <Stethoscope className="h-6 w-6" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                {user?.doctor_name ?? user?.name}
              </h2>
              <p className="text-xs text-slate-600">
                {user?.department_name ?? "Nepal Mediciti OPD"} ·{" "}
                <code>{user?.doctor_code ?? user?.user_code}</code>
              </p>
            </div>
          </div>

          <Link
            to="/portal/doctor/opd-visits"
            className="rounded-lg bg-brand-600 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-700"
          >
            Open OPD Visit Queue
          </Link>
        </div>
      </div>

      {visitsQuery.isLoading ? <LoadingState message="Loading doctor visits..." /> : null}
      {visitsQuery.isError ? (
        <ErrorState
          message={visitsQuery.error.message}
          onRetry={() => visitsQuery.refetch()}
        />
      ) : null}

      {visitsQuery.data ? (
        <div className="grid gap-4 sm:grid-cols-3">
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <p className="text-xs font-medium text-slate-500">Total Assigned Visits</p>
            <p className="mt-1 text-2xl font-bold text-slate-900">
              {visitsQuery.data.total}
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="flex items-center gap-1.5 text-xs font-medium text-amber-700">
              <Clock className="h-4 w-4" />
              Pending / Checked-in
            </div>
            <p className="mt-1 text-2xl font-bold text-slate-900">{pendingCount}</p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="flex items-center gap-1.5 text-xs font-medium text-emerald-700">
              <ClipboardCheck className="h-4 w-4" />
              Completed Visits
            </div>
            <p className="mt-1 text-2xl font-bold text-slate-900">{completedCount}</p>
          </div>
        </div>
      ) : null}
    </div>
  );
}
