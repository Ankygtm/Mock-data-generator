import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { EmptyState, ErrorState, LoadingState } from "../../../components/ui/StateViews";
import { VisitDetailPanel } from "../../../components/ui/VisitDetailPanel";
import { hospitalApi } from "../../../lib/api";

export function DoctorPatientLookupPage() {
  const [inputCode, setInputCode] = useState("PAT-0001");
  const [activeCode, setActiveCode] = useState("PAT-0001");

  const summaryQuery = useQuery({
    queryKey: ["doctor-lookup-summary", activeCode],
    queryFn: () => hospitalApi.getPatientClinicalSummary(activeCode),
    enabled: Boolean(activeCode.trim()),
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    setActiveCode(inputCode.trim());
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Patient Clinical History</h1>
        <p className="mt-1 text-sm text-slate-600">
          Look up a patient&apos;s allergies, medications, and past confirmed OPD visits.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="flex flex-wrap gap-2">
        <input
          type="text"
          value={inputCode}
          onChange={(e) => setInputCode(e.target.value)}
          placeholder="Patient code (e.g., PAT-0001)"
          aria-label="Patient code"
          className="w-64 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
        />
        <button
          type="submit"
          className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
        >
          <Search className="h-4 w-4" />
          Lookup Summary
        </button>
      </form>

      {summaryQuery.isLoading ? <LoadingState message="Loading patient summary..." /> : null}
      {summaryQuery.isError ? (
        <ErrorState
          message={summaryQuery.error.message}
          onRetry={() => summaryQuery.refetch()}
        />
      ) : null}

      {summaryQuery.data ? (
        <div className="space-y-4">
          <div className="rounded-xl border border-slate-200 bg-white p-5 text-sm">
            <p className="font-semibold text-slate-900">
              {summaryQuery.data.patient.full_name} ({summaryQuery.data.patient.patient_code})
            </p>
            <p className="mt-1 text-xs text-slate-600">{summaryQuery.data.summary_text}</p>
          </div>
          {summaryQuery.data.visit_history.length === 0 ? (
            <EmptyState title="No visit history for this patient" />
          ) : (
            summaryQuery.data.visit_history.map((v) => (
              <VisitDetailPanel key={v.visit_code} visit={v} />
            ))
          )}
        </div>
      ) : null}
    </div>
  );
}
