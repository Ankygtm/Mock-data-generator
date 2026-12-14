import { Link, Outlet } from "react-router-dom";
import { Building2, LogOut, ShieldCheck, User } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { FloatingChatbotWidget } from "./FloatingChatbotWidget";

export function PublicLayout() {
  const { user, logout } = useAuth();

  const portalPath =
    user?.user_type === "stakeholder"
      ? "/portal/stakeholder/overview"
      : user?.user_type === "doctor"
      ? "/portal/doctor/overview"
      : "/portal/login";

  return (
    <div className="flex min-h-screen flex-col bg-slate-50">
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 py-3">
          <Link to="/" className="flex items-center gap-2 text-brand-700">
            <Building2 className="h-6 w-6" />
            <div>
              <span className="block text-base font-bold leading-none">
                Nepal Mediciti Hospital
              </span>
              <span className="text-[11px] text-slate-500">
                Bhaisepati, Lalitpur
              </span>
            </div>
          </Link>

          <nav aria-label="Main navigation" className="flex items-center gap-4 text-sm font-medium text-slate-600">
            <a href="#about" className="hover:text-brand-700">
              About
            </a>
            <a href="#services" className="hover:text-brand-700">
              Services
            </a>
            <a href="#contact" className="hover:text-brand-700">
              Contact
            </a>
          </nav>

          <div className="flex items-center gap-2">
            {user ? (
              <>
                <span className="hidden items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700 sm:inline-flex">
                  <User className="h-3.5 w-3.5" />
                  {user.name} ({user.user_type})
                </span>
                {user.user_type !== "customer" ? (
                  <Link
                    to={portalPath}
                    className="rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-700"
                  >
                    Open Portal
                  </Link>
                ) : null}
                <button
                  type="button"
                  onClick={logout}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  Logout
                </button>
              </>
            ) : (
              <>
                <Link
                  to="/login"
                  className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
                >
                  Customer Login
                </Link>
                <Link
                  to="/portal/login"
                  className="inline-flex items-center gap-1 rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-700"
                >
                  <ShieldCheck className="h-3.5 w-3.5" />
                  Staff Portal
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8">
        <Outlet />
      </main>

      <footer className="border-t border-slate-200 bg-white py-5 text-center text-xs text-slate-500">
        Nepal Mediciti Hospital · Sainbu, Bhaisepati, Lalitpur · Kathmandu Valley, Nepal
      </footer>

      <FloatingChatbotWidget />
    </div>
  );
}
