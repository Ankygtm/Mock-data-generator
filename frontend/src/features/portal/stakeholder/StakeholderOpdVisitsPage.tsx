import { useMemo, useState } from "react";
import { Search } from "lucide-react";
import { EmptyState } from "../../../components/ui/StateViews";
import { StatusBadge } from "../../../components/ui/StatusBadge";
import { VisitDetailPanel } from "../../../components/ui/VisitDetailPanel";
import { STATIC_OPD_VISITS } from "../../../lib/staticDemoData";
import type { OpdVisitDetailOut } from "../../../lib/types";

export function StakeholderOpdVisitsPage() {
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [search, setSearch] = useState("");
  const [selectedVisitCode, setSelectedVisitCode] = useState<string | null>(null);

  const visits = useMemo(() => {
    const q = search.trim().toLowerCase();
    return STATIC_OPD_VISITS.filter((v) => {
      if (statusFilter !== "all" && v.visit_status !== statusFilter) {
        return false;
      }
      if (!q) return true;
      return (
        v.visit_code.toLowerCase().includes(q) ||
        v.appointment_code.toLowerCase().includes(q) ||
        v.patient_name.toLowerCase().includes(q) ||
        v.patient_code.toLowerCase().includes(q) ||
        v.doctor_name.toLowerCase().includes(q) ||
        v.department_name.toLowerCase().includes(q)
      );
    });
  }, [statusFilter, search]);

  const activeVisit: OpdVisitDetailOut | null =
    visits.find((v) => v.visit_code === selectedVisitCode) ?? visits[0] ?? null;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">OPD Visit Explorer</h1>
          <p className="mt-1 text-sm text-slate-600">
            Sample OPD visits, digital prescriptions, recommended tests, and visit revenue (
            {visits.length} shown).
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Visit, patient, or doctor..."
              className="rounded-lg border border-slate-300 bg-white py-2 pl-9 pr-3 text-sm"
            />
          </div>
          <select
            aria-label="Filter by visit status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
          >
            <option value="all">All Statuses</option>
            <option value="completed">Completed</option>
            <option value="pending">Pending</option>
            <option value="checked_in">Checked In</option>
          </select>
        </div>
      </div>

      {visits.length === 0 ? (
        <EmptyState title="No OPD visits matched your filters" />
      ) : (
        <div className="grid gap-5 lg:grid-cols-12">
          <div className="space-y-2 lg:col-span-5">
            {visits.map((visit) => {
              const selected = activeVisit?.visit_code === visit.visit_code;
              return (
                <button
                  key={visit.visit_code}
                  type="button"
                  onClick={() => setSelectedVisitCode(visit.visit_code)}
                  className={`w-full rounded-xl border p-3.5 text-left transition ${
                    selected
                      ? "border-brand-600 bg-brand-50/70"
                      : "border-slate-200 bg-white hover:border-slate-300"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-slate-900">
                      {visit.visit_code} · {visit.patient_name}
                    </span>
                    <StatusBadge status={visit.visit_status} />
                  </div>
                  <p className="mt-1 text-xs text-slate-600">
                    {visit.doctor_name} · {visit.department_name}
                  </p>
                  <div className="mt-1.5 flex items-center justify-between text-xs text-slate-500">
                    <span>{visit.visit_date}</span>
                    <span className="font-medium text-slate-800">
                      NPR {visit.revenue.total_visit_revenue_npr.toLocaleString()}
                    </span>
                  </div>
                </button>
              );
            })}
          </div>

          <div className="lg:col-span-7">
            {activeVisit ? <VisitDetailPanel visit={activeVisit} /> : null}
          </div>
        </div>
      )}
    </div>
  );
}
