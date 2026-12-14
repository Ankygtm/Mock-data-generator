interface StatusBadgeProps {
  status: string;
}

const STYLES: Record<string, string> = {
  completed: "bg-emerald-50 text-emerald-700 border-emerald-200",
  pending: "bg-amber-50 text-amber-700 border-amber-200",
  checked_in: "bg-sky-50 text-sky-700 border-sky-200",
  cancelled: "bg-rose-50 text-rose-700 border-rose-200",
  no_show: "bg-slate-100 text-slate-600 border-slate-200",
  returning: "bg-indigo-50 text-indigo-700 border-indigo-200",
  new: "bg-teal-50 text-teal-700 border-teal-200",
  follow_up: "bg-indigo-50 text-indigo-700 border-indigo-200",
  new_consultation: "bg-teal-50 text-teal-700 border-teal-200",
  stakeholder: "bg-purple-50 text-purple-700 border-purple-200",
  doctor: "bg-sky-50 text-sky-700 border-sky-200",
  customer: "bg-emerald-50 text-emerald-700 border-emerald-200",
};

export function StatusBadge({ status }: StatusBadgeProps) {
  const key = status.toLowerCase();
  const color = STYLES[key] ?? "bg-slate-100 text-slate-700 border-slate-200";
  const label = status.replace(/_/g, " ");
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${color}`}
    >
      {label}
    </span>
  );
}
