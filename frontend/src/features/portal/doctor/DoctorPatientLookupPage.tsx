import { useState, type FormEvent } from "react";
import { Search } from "lucide-react";
import { EmptyState } from "../../../components/ui/StateViews";
import { VisitDetailPanel } from "../../../components/ui/VisitDetailPanel";
import { STATIC_PATIENT_SUMMARIES } from "../../../lib/staticDemoData";

export function DoctorPatientLookupPage() {
  const [inputCode, setInputCode] = useState("PAT-0001");
  const [activeCode, setActiveCode] = useState("PAT-0001");

  const summary =
    STATIC_PATIENT_SUMMARIES[activeCode.trim().toUpperCase()] ??
    Object.values(STATIC_PATIENT_SUMMARIES).find((entry) =>
      entry.patient.full_name.toLowerCase().includes(activeCode.trim().toLowerCase())
    ) ??
    null;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    setActiveCode(inputCode.trim());
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Patient Clinical History</h1>
        <p className="mt-1 text-sm text-slate-600">
          Look up sample patient summaries by code (PAT-0001, PAT-0002, PAT-0003) or name.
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

      {!summary ? (
        <EmptyState
          title="No sample patient matched"
          description="Try PAT-0001, PAT-0002, or PAT-0003."
        />
      ) : (
        <div className="space-y-4">
          <div className="rounded-xl border border-slate-200 bg-white p-5 text-sm">
            <p className="font-semibold text-slate-900">
              {summary.patient.full_name} ({summary.patient.patient_code})
            </p>
            <p className="mt-1 text-xs text-slate-600">{summary.summary_text}</p>
          </div>
          {summary.visit_history.length === 0 ? (
            <EmptyState title="No visit history for this patient" />
          ) : (
            summary.visit_history.map((v) => (
              <VisitDetailPanel key={v.visit_code} visit={v} />
            ))
          )}
        </div>
      )}
    </div>
  );
}
