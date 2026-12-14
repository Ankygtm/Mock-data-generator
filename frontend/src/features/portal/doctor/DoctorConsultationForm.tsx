import { useState, type FormEvent } from "react";
import { Plus, Trash2 } from "lucide-react";
import { ErrorState } from "../../../components/ui/StateViews";
import { ApiError, hospitalApi } from "../../../lib/api";
import type { OpdVisitDetailOut } from "../../../lib/types";

interface DoctorConsultationFormProps {
  visit: OpdVisitDetailOut;
  onConfirmed: (updated: OpdVisitDetailOut) => void;
}

interface RxDraft {
  medication_name: string;
  dosage: string;
  frequency: string;
  route: string;
  timing: string;
  duration_days: number;
  instructions: string;
}

interface TestDraft {
  test_name: string;
  test_category: string;
  priority: "routine" | "urgent";
  test_fee_npr: number;
}

export function DoctorConsultationForm({
  visit,
  onConfirmed,
}: DoctorConsultationFormProps) {
  const [chiefComplaint, setChiefComplaint] = useState(visit.chief_complaint ?? "");
  const [clinicalNotes, setClinicalNotes] = useState("");
  const [examinationFindings, setExaminationFindings] = useState("");
  const [vitalsSummary, setVitalsSummary] = useState("BP 120/80 mmHg, HR 76 bpm, SpO2 98%");
  const [advice, setAdvice] = useState("");
  const [followUpDate, setFollowUpDate] = useState("");
  const [knownAllergies, setKnownAllergies] = useState("");

  const [diagnosisName, setDiagnosisName] = useState("");
  const [icd10Code, setIcd10Code] = useState("R69");
  const [severity, setSeverity] = useState<"mild" | "moderate" | "severe">("moderate");

  const [prescriptions, setPrescriptions] = useState<RxDraft[]>([
    {
      medication_name: "",
      dosage: "",
      frequency: "Once daily",
      route: "Oral",
      timing: "After food",
      duration_days: 7,
      instructions: "",
    },
  ]);

  const [tests, setTests] = useState<TestDraft[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const validRx = prescriptions.filter((rx) => rx.medication_name.trim() && rx.dosage.trim());
      const validTests = tests.filter((t) => t.test_name.trim());
      const confirmed = await hospitalApi.confirmOpdVisit(visit.appointment_code, {
        chief_complaint: chiefComplaint.trim() || undefined,
        clinical_notes: clinicalNotes.trim() || undefined,
        examination_findings: examinationFindings.trim() || undefined,
        vitals_summary: vitalsSummary.trim() || undefined,
        advice_and_precautions: advice.trim() || undefined,
        follow_up_date: followUpDate || undefined,
        known_allergies: knownAllergies.trim() || undefined,
        diagnoses: diagnosisName.trim()
          ? [
              {
                diagnosis_name: diagnosisName.trim(),
                icd10_code: icd10Code.trim() || "R69",
                diagnosis_type: "primary",
                severity,
              },
            ]
          : [],
        prescriptions: validRx.map((rx) => ({
          medication_name: rx.medication_name.trim(),
          dosage: rx.dosage.trim(),
          frequency: rx.frequency.trim(),
          route: rx.route.trim() || "Oral",
          timing: rx.timing.trim() || undefined,
          duration_days: Number(rx.duration_days) || 7,
          instructions: rx.instructions.trim() || undefined,
        })),
        recommended_tests: validTests.map((t) => ({
          test_name: t.test_name.trim(),
          test_category: t.test_category.trim() || "General Diagnostics",
          priority: t.priority,
          test_fee_npr: Number(t.test_fee_npr) || 500,
        })),
      });
      onConfirmed(confirmed);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not confirm OPD visit.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form
      onSubmit={handleSubmit}
      className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
    >
      <h3 className="text-base font-semibold text-slate-900">
        Digital Consultation & Prescription Form ({visit.visit_code})
      </h3>

      {error ? <ErrorState message={error} /> : null}

      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <label className="block text-xs font-medium text-slate-700">Chief Complaint</label>
          <input
            value={chiefComplaint}
            onChange={(e) => setChiefComplaint(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-700">Vitals Summary</label>
          <input
            value={vitalsSummary}
            onChange={(e) => setVitalsSummary(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          />
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <label className="block text-xs font-medium text-slate-700">Clinical Notes</label>
          <textarea
            rows={2}
            value={clinicalNotes}
            onChange={(e) => setClinicalNotes(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-700">Examination Findings</label>
          <textarea
            rows={2}
            value={examinationFindings}
            onChange={(e) => setExaminationFindings(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          />
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        <div>
          <label className="block text-xs font-medium text-slate-700">Primary Diagnosis</label>
          <input
            value={diagnosisName}
            onChange={(e) => setDiagnosisName(e.target.value)}
            placeholder="e.g., Hypertension"
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-700">ICD-10 & Severity</label>
          <div className="mt-1 flex gap-2">
            <input
              value={icd10Code}
              onChange={(e) => setIcd10Code(e.target.value)}
              className="w-20 rounded-lg border border-slate-300 px-2 py-1.5 text-sm"
            />
            <select
              value={severity}
              onChange={(e) => setSeverity(e.target.value as "mild" | "moderate" | "severe")}
              className="flex-1 rounded-lg border border-slate-300 px-2 py-1.5 text-sm"
            >
              <option value="mild">Mild</option>
              <option value="moderate">Moderate</option>
              <option value="severe">Severe</option>
            </select>
          </div>
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-700">Known Allergies</label>
          <input
            value={knownAllergies}
            onChange={(e) => setKnownAllergies(e.target.value)}
            placeholder="Optional (e.g., Penicillin)"
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          />
        </div>
      </div>

      {/* Prescriptions */}
      <div className="space-y-2 border-t border-slate-100 pt-3">
        <div className="flex items-center justify-between">
          <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Prescriptions
          </span>
          <button
            type="button"
            onClick={() =>
              setPrescriptions((prev) => [
                ...prev,
                {
                  medication_name: "",
                  dosage: "",
                  frequency: "Once daily",
                  route: "Oral",
                  timing: "After food",
                  duration_days: 7,
                  instructions: "",
                },
              ])
            }
            className="inline-flex items-center gap-1 text-xs font-medium text-brand-600 hover:underline"
          >
            <Plus className="h-3.5 w-3.5" /> Add Medication
          </button>
        </div>

        {prescriptions.map((rx, idx) => (
          <div key={idx} className="grid gap-2 rounded-lg bg-slate-50 p-2.5 sm:grid-cols-6">
            <input
              placeholder="Medication"
              value={rx.medication_name}
              onChange={(e) =>
                setPrescriptions((prev) =>
                  prev.map((item, i) =>
                    i === idx ? { ...item, medication_name: e.target.value } : item
                  )
                )
              }
              className="rounded border border-slate-300 bg-white px-2 py-1 text-xs sm:col-span-2"
            />
            <input
              placeholder="Dosage (5 mg)"
              value={rx.dosage}
              onChange={(e) =>
                setPrescriptions((prev) =>
                  prev.map((item, i) => (i === idx ? { ...item, dosage: e.target.value } : item))
                )
              }
              className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
            />
            <input
              placeholder="Frequency"
              value={rx.frequency}
              onChange={(e) =>
                setPrescriptions((prev) =>
                  prev.map((item, i) =>
                    i === idx ? { ...item, frequency: e.target.value } : item
                  )
                )
              }
              className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
            />
            <input
              type="number"
              min={1}
              value={rx.duration_days}
              onChange={(e) =>
                setPrescriptions((prev) =>
                  prev.map((item, i) =>
                    i === idx ? { ...item, duration_days: Number(e.target.value) } : item
                  )
                )
              }
              className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
            />
            <button
              type="button"
              aria-label="Remove prescription"
              onClick={() =>
                setPrescriptions((prev) => prev.filter((_, i) => i !== idx))
              }
              className="inline-flex items-center justify-center rounded border border-slate-200 bg-white text-rose-600 hover:bg-rose-50"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </div>
        ))}
      </div>

      {/* Recommended Tests */}
      <div className="space-y-2 border-t border-slate-100 pt-3">
        <div className="flex items-center justify-between">
          <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Recommended Lab Tests (Linked Revenue)
          </span>
          <button
            type="button"
            onClick={() =>
              setTests((prev) => [
                ...prev,
                {
                  test_name: "",
                  test_category: "Biochemistry",
                  priority: "routine",
                  test_fee_npr: 800,
                },
              ])
            }
            className="inline-flex items-center gap-1 text-xs font-medium text-brand-600 hover:underline"
          >
            <Plus className="h-3.5 w-3.5" /> Add Test
          </button>
        </div>

        {tests.map((test, idx) => (
          <div key={idx} className="grid gap-2 rounded-lg bg-slate-50 p-2.5 sm:grid-cols-5">
            <input
              placeholder="Test Name (e.g., Lipid Profile)"
              value={test.test_name}
              onChange={(e) =>
                setTests((prev) =>
                  prev.map((item, i) =>
                    i === idx ? { ...item, test_name: e.target.value } : item
                  )
                )
              }
              className="rounded border border-slate-300 bg-white px-2 py-1 text-xs sm:col-span-2"
            />
            <input
              placeholder="Category"
              value={test.test_category}
              onChange={(e) =>
                setTests((prev) =>
                  prev.map((item, i) =>
                    i === idx ? { ...item, test_category: e.target.value } : item
                  )
                )
              }
              className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
            />
            <input
              type="number"
              min={1}
              value={test.test_fee_npr}
              onChange={(e) =>
                setTests((prev) =>
                  prev.map((item, i) =>
                    i === idx ? { ...item, test_fee_npr: Number(e.target.value) } : item
                  )
                )
              }
              className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
            />
            <button
              type="button"
              aria-label="Remove test"
              onClick={() => setTests((prev) => prev.filter((_, i) => i !== idx))}
              className="inline-flex items-center justify-center rounded border border-slate-200 bg-white text-rose-600 hover:bg-rose-50"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </div>
        ))}
      </div>

      <div className="grid gap-3 border-t border-slate-100 pt-3 sm:grid-cols-2">
        <div>
          <label className="block text-xs font-medium text-slate-700">
            Advice & Precautions
          </label>
          <input
            value={advice}
            onChange={(e) => setAdvice(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-700">Follow-up Date</label>
          <input
            type="date"
            value={followUpDate}
            onChange={(e) => setFollowUpDate(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
          />
        </div>
      </div>

      <button
        type="submit"
        disabled={submitting}
        className="w-full rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
      >
        {submitting ? "Confirming OPD Visit..." : "Confirm Visit & Save Prescription"}
      </button>
    </form>
  );
}
