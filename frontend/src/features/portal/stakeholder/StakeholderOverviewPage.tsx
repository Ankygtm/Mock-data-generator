import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ErrorState, LoadingState } from "../../../components/ui/StateViews";
import { hospitalApi } from "../../../lib/api";

export function StakeholderOverviewPage() {
  const [scope, setScope] = useState<"this_month" | "all_time" | "date_range">("all_time");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["patient-intelligence", scope, startDate, endDate],
    queryFn: () =>
      hospitalApi.getPatientIntelligence({
        scope,
        start_date: scope === "date_range" && startDate ? startDate : undefined,
        end_date: scope === "date_range" && endDate ? endDate : undefined,
      }),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Stakeholder Overview</h1>
          <p className="mt-1 text-sm text-slate-600">
            Key OPD visit, linked revenue, returning patient, prescription, and location
            metrics for Nepal Mediciti.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {(["this_month", "all_time", "date_range"] as const).map((item) => (
            <button
              key={item}
              type="button"
              onClick={() => setScope(item)}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
                scope === item
                  ? "bg-brand-600 text-white"
                  : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
              }`}
            >
              {item === "this_month"
                ? "This Month"
                : item === "all_time"
                ? "All Time"
                : "Custom Range"}
            </button>
          ))}
          {scope === "date_range" ? (
            <>
              <input
                type="date"
                aria-label="Start date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
              />
              <input
                type="date"
                aria-label="End date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
              />
            </>
          ) : null}
        </div>
      </div>

      {isLoading ? <LoadingState message="Loading stakeholder report..." /> : null}
      {isError ? <ErrorState message={error.message} onRetry={() => refetch()} /> : null}

      {data ? (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs font-medium text-slate-500">Total OPD Visits</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">
                {data.opd_visits.total_opd_visits.toLocaleString()}
              </p>
              <p className="mt-1 text-xs text-slate-600">
                {data.opd_visits.completed_opd_visits} completed ·{" "}
                {data.opd_visits.pending_opd_visits} pending
              </p>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs font-medium text-slate-500">Realized Revenue</p>
              <p className="mt-1 text-2xl font-bold text-brand-700">
                NPR {data.revenue.total_realized_revenue_npr.toLocaleString()}
              </p>
              <p className="mt-1 text-xs text-slate-600">
                Consult: {data.revenue.completed_consultation_revenue_npr.toLocaleString()} ·
                Tests: {data.revenue.recommended_tests_revenue_npr.toLocaleString()}
              </p>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs font-medium text-slate-500">Returning Patients</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">
                {data.returning_patients.total_returning_patients} /{" "}
                {data.returning_patients.total_unique_patients_visited}
              </p>
              <p className="mt-1 text-xs text-slate-600">
                {data.returning_patients.returning_patient_rate_pct}% return rate
              </p>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs font-medium text-slate-500">Most Common Diagnosis</p>
              <p className="mt-1 truncate text-base font-bold text-slate-900">
                {data.most_common_disease?.disease_name ?? "No diagnoses yet"}
              </p>
              <p className="mt-1 text-xs text-slate-600">
                {data.most_common_disease
                  ? `${data.most_common_disease.case_count} cases · ${data.most_common_disease.top_department}`
                  : data.date_range.label}
              </p>
            </div>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-200 bg-white p-5">
              <h2 className="mb-3 text-sm font-semibold text-slate-900">
                Top Departments by OPD Visits & Revenue
              </h2>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 text-slate-500">
                    <tr>
                      <th className="py-2 pr-3">Department</th>
                      <th className="py-2 pr-3">Visits</th>
                      <th className="py-2 text-right">Total Revenue (NPR)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.opd_visits.by_department.slice(0, 8).map((dept) => (
                      <tr key={dept.department_id}>
                        <td className="py-2 pr-3 font-medium text-slate-800">
                          {dept.department_name}
                        </td>
                        <td className="py-2 pr-3 text-slate-600">
                          {dept.completed_visits} / {dept.total_visits}
                        </td>
                        <td className="py-2 text-right font-medium text-slate-900">
                          {dept.total_revenue_npr.toLocaleString()}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5">
              <h2 className="mb-3 text-sm font-semibold text-slate-900">
                Patient Distribution by Municipality
              </h2>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 text-slate-500">
                    <tr>
                      <th className="py-2 pr-3">Municipality</th>
                      <th className="py-2 pr-3">Patients</th>
                      <th className="py-2 pr-3">OPD Visits</th>
                      <th className="py-2 text-right">Share</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.location_wise_patients.by_municipality.slice(0, 8).map((loc) => (
                      <tr key={loc.municipality}>
                        <td className="py-2 pr-3 font-medium text-slate-800">
                          {loc.municipality}
                        </td>
                        <td className="py-2 pr-3 text-slate-600">{loc.unique_patients}</td>
                        <td className="py-2 pr-3 text-slate-600">{loc.total_opd_visits}</td>
                        <td className="py-2 text-right text-slate-700">{loc.share_pct}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </>
      ) : null}
    </div>
  );
}
