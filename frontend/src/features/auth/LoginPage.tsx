import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Building2, KeyRound, Stethoscope, User, UserCheck } from "lucide-react";
import { ApiError } from "../../lib/api";
import type { UserType } from "../../lib/types";
import { useAuth } from "./AuthContext";

const ROLE_OPTIONS: Array<{
  id: UserType;
  label: string;
  subtitle: string;
  demoUsername: string;
}> = [
  {
    id: "stakeholder",
    label: "Stakeholder",
    subtitle: "Executive reports, OPD visits & AI Assistant",
    demoUsername: "stakeholder",
  },
  {
    id: "doctor",
    label: "Doctor",
    subtitle: "OPD queue, patient history & digital Rx",
    demoUsername: "doctor",
  },
  {
    id: "customer",
    label: "Patient / Customer",
    subtitle: "Personal appointments & prescription history",
    demoUsername: "patient",
  },
];

export function LoginPage() {
  const { login, register } = useAuth();
  const navigate = useNavigate();

  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [role, setRole] = useState<UserType>("stakeholder");
  const [identifier, setIdentifier] = useState("stakeholder");
  const [password, setPassword] = useState("password123");

  // Basic Customer Sign-up state
  const [fullName, setFullName] = useState("");
  const [regUsername, setRegUsername] = useState("");
  const [regEmail, setRegEmail] = useState("");
  const [regPassword, setRegPassword] = useState("");
  const [phone, setPhone] = useState("");
  const [dob, setDob] = useState("");
  const [gender, setGender] = useState<"male" | "female" | "other">("female");
  const [address, setAddress] = useState("");

  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const navigateByRole = (userType: UserType) => {
    if (userType === "stakeholder") {
      navigate("/portal/stakeholder/overview");
    } else if (userType === "doctor") {
      navigate("/portal/doctor/overview");
    } else {
      navigate("/");
    }
  };

  const handleSelectRole = (nextRole: UserType) => {
    setRole(nextRole);
    setError(null);
    const opt = ROLE_OPTIONS.find((o) => o.id === nextRole);
    if (opt) {
      setIdentifier(opt.demoUsername);
      setPassword("password123");
    }
  };

  const handleSignIn = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const user = await login({
        identifier,
        password,
        expected_user_type: role,
      });
      navigateByRole(user.user_type);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to sign in.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleSignUp = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const user = await register({
        name: fullName,
        username: regUsername,
        email: regEmail,
        password: regPassword,
        user_type: "customer",
        phone_number: phone || undefined,
        date_of_birth: dob || undefined,
        gender,
        address: address || undefined,
      });
      navigateByRole(user.user_type);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to register account.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col justify-center bg-slate-100 px-4 py-10">
      <div className="mx-auto w-full max-w-lg">
        <div className="mb-6 text-center">
          <Link to="/" className="inline-flex items-center gap-2 text-brand-700">
            <Building2 className="h-7 w-7" />
            <span className="text-xl font-bold tracking-tight">Nepal Mediciti Hospital</span>
          </Link>
          <p className="mt-1 text-sm text-slate-600">
            Portal & Patient Account Access
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="mb-5 flex rounded-lg bg-slate-100 p-1">
            <button
              type="button"
              onClick={() => {
                setMode("signin");
                setError(null);
              }}
              className={`flex-1 rounded-md py-2 text-sm font-medium transition ${
                mode === "signin"
                  ? "bg-white text-slate-900 shadow-xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Sign In (All Users)
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("signup");
                setError(null);
              }}
              className={`flex-1 rounded-md py-2 text-sm font-medium transition ${
                mode === "signup"
                  ? "bg-white text-slate-900 shadow-xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              New Patient Sign Up
            </button>
          </div>

          {error ? (
            <div
              role="alert"
              className="mb-4 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700"
            >
              {error}
            </div>
          ) : null}

          {mode === "signin" ? (
            <form onSubmit={handleSignIn} className="space-y-4">
              <div>
                <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Select User Type
                </p>
                <div className="grid grid-cols-3 gap-2">
                  {ROLE_OPTIONS.map((opt) => {
                    const active = role === opt.id;
                    const Icon =
                      opt.id === "stakeholder"
                        ? UserCheck
                        : opt.id === "doctor"
                        ? Stethoscope
                        : User;
                    return (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() => handleSelectRole(opt.id)}
                        className={`flex flex-col items-start rounded-xl border p-2.5 text-left transition ${
                          active
                            ? "border-brand-600 bg-brand-50 text-brand-700"
                            : "border-slate-200 bg-white text-slate-700 hover:border-slate-300"
                        }`}
                      >
                        <Icon className="mb-1 h-4 w-4" />
                        <span className="text-xs font-semibold">{opt.label}</span>
                        <span className="mt-0.5 text-[11px] leading-tight text-slate-500">
                          Demo: {opt.demoUsername}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div>
                <label
                  htmlFor="login-identifier"
                  className="block text-sm font-medium text-slate-700"
                >
                  Username or Email
                </label>
                <input
                  id="login-identifier"
                  type="text"
                  required
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-600 focus:outline-none"
                  placeholder="stakeholder, doctor, or patient"
                />
              </div>

              <div>
                <label
                  htmlFor="login-password"
                  className="block text-sm font-medium text-slate-700"
                >
                  Password
                </label>
                <input
                  id="login-password"
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-600 focus:outline-none"
                />
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="flex w-full items-center justify-center gap-2 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
              >
                <KeyRound className="h-4 w-4" />
                {submitting ? "Signing in..." : `Sign In as ${role}`}
              </button>

              <p className="text-center text-xs text-slate-500">
                Demo password for seeded accounts: <code>password123</code>
              </p>
            </form>
          ) : (
            <form onSubmit={handleSignUp} className="space-y-3">
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label htmlFor="reg-name" className="block text-xs font-medium text-slate-700">
                    Full Name
                  </label>
                  <input
                    id="reg-name"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="reg-username" className="block text-xs font-medium text-slate-700">
                    Username
                  </label>
                  <input
                    id="reg-username"
                    required
                    value={regUsername}
                    onChange={(e) => setRegUsername(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label htmlFor="reg-email" className="block text-xs font-medium text-slate-700">
                    Email
                  </label>
                  <input
                    id="reg-email"
                    type="email"
                    required
                    value={regEmail}
                    onChange={(e) => setRegEmail(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="reg-password" className="block text-xs font-medium text-slate-700">
                    Password (min 6 chars)
                  </label>
                  <input
                    id="reg-password"
                    type="password"
                    minLength={6}
                    required
                    value={regPassword}
                    onChange={(e) => setRegPassword(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div className="grid gap-3 sm:grid-cols-3">
                <div>
                  <label htmlFor="reg-phone" className="block text-xs font-medium text-slate-700">
                    Phone Number
                  </label>
                  <input
                    id="reg-phone"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="9841..."
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="reg-dob" className="block text-xs font-medium text-slate-700">
                    Date of Birth
                  </label>
                  <input
                    id="reg-dob"
                    type="date"
                    value={dob}
                    onChange={(e) => setDob(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="reg-gender" className="block text-xs font-medium text-slate-700">
                    Gender
                  </label>
                  <select
                    id="reg-gender"
                    value={gender}
                    onChange={(e) => setGender(e.target.value as "male" | "female" | "other")}
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="female">Female</option>
                    <option value="male">Male</option>
                    <option value="other">Other</option>
                  </select>
                </div>
              </div>

              <div>
                <label htmlFor="reg-address" className="block text-xs font-medium text-slate-700">
                  Address
                </label>
                <input
                  id="reg-address"
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  placeholder="Jawalakhel, Lalitpur"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="w-full rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
              >
                {submitting ? "Creating account..." : "Create Customer Account"}
              </button>
            </form>
          )}
        </div>

        <p className="mt-4 text-center text-xs text-slate-500">
          Looking to browse as a guest?{" "}
          <Link to="/" className="font-medium text-brand-600 hover:underline">
            Return to Nepal Mediciti Website
          </Link>
        </p>
      </div>
    </div>
  );
}
