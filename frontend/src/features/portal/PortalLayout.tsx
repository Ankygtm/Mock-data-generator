import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import {
  Bot,
  Building2,
  ClipboardList,
  ExternalLink,
  LayoutDashboard,
  LogOut,
  Users,
} from "lucide-react";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { useAuth } from "../auth/AuthContext";
import { DoctorAiAssistantPage } from "./doctor/DoctorAiAssistantPage";
import { StakeholderAiAssistantPage } from "./stakeholder/StakeholderAiAssistantPage";

export function PortalLayout() {
  const { user, logout } = useAuth();
  const location = useLocation();
  const isAiAssistantRoute = location.pathname.endsWith("/ai-assistant");
  const [hasMountedAssistant, setHasMountedAssistant] = useState(isAiAssistantRoute);

  useEffect(() => {
    if (isAiAssistantRoute && !hasMountedAssistant) {
      setHasMountedAssistant(true);
    }
  }, [isAiAssistantRoute, hasMountedAssistant]);

  if (!user) return null;

  const isStakeholder = user.user_type === "stakeholder";
  const navItems = isStakeholder
    ? [
        {
          to: "/portal/stakeholder/overview",
          label: "Overview",
          icon: LayoutDashboard,
        },
        {
          to: "/portal/stakeholder/opd-visits",
          label: "OPD Visit",
          icon: ClipboardList,
        },
        {
          to: "/portal/stakeholder/ai-assistant",
          label: "AI Assistant",
          icon: Bot,
        },
      ]
    : [
        {
          to: "/portal/doctor/overview",
          label: "Overview",
          icon: LayoutDashboard,
        },
        {
          to: "/portal/doctor/opd-visits",
          label: "OPD Visits",
          icon: ClipboardList,
        },
        {
          to: "/portal/doctor/patients",
          label: "Patient Records",
          icon: Users,
        },
        {
          to: "/portal/doctor/ai-assistant",
          label: "AI Assistant",
          icon: Bot,
        },
      ];

  return (
    <div className="flex min-h-screen bg-slate-100">
      <aside className="flex w-64 shrink-0 flex-col border-r border-slate-200 bg-white">
        <div className="border-b border-slate-200 px-5 py-4">
          <div className="flex items-center gap-2 text-brand-700">
            <Building2 className="h-6 w-6 shrink-0" />
            <div>
              <span className="block text-sm font-bold leading-tight">
                Nepal Mediciti
              </span>
              <span className="text-[11px] text-slate-500">Internal Portal</span>
            </div>
          </div>
        </div>

        <nav aria-label="Portal sidebar" className="flex-1 space-y-1 p-3">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
                    isActive
                      ? "bg-brand-50 text-brand-700"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-slate-200 p-4 text-xs">
          <div className="mb-3 space-y-1">
            <div className="flex items-center justify-between gap-2">
              <span className="truncate font-semibold text-slate-900">{user.name}</span>
              <StatusBadge status={user.user_type} />
            </div>
            <p className="truncate text-slate-500">@{user.username}</p>
            <p className="truncate text-slate-500">{user.email}</p>
          </div>
          <div className="flex flex-col gap-1.5">
            <Link
              to="/"
              className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-50"
            >
              <ExternalLink className="h-3.5 w-3.5" />
              Public Website
            </Link>
            <button
              type="button"
              onClick={logout}
              className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 font-medium text-slate-700 hover:bg-rose-50 hover:text-rose-700"
            >
              <LogOut className="h-3.5 w-3.5" />
              Sign Out
            </button>
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <main className="flex-1 p-4 sm:p-6">
          <div className={isAiAssistantRoute ? "hidden" : "block"}>
            <Outlet />
          </div>
          {hasMountedAssistant ? (
            <div
              className={isAiAssistantRoute ? "block" : "hidden"}
              aria-hidden={!isAiAssistantRoute}
            >
              {isStakeholder ? <StakeholderAiAssistantPage /> : <DoctorAiAssistantPage />}
            </div>
          ) : null}
        </main>
      </div>
    </div>
  );
}
