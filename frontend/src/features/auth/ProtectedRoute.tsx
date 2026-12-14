import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { LoadingState } from "../../components/ui/StateViews";
import type { UserType } from "../../lib/types";
import { useAuth } from "./AuthContext";

interface ProtectedRouteProps {
  allowedRoles: UserType[];
  children: ReactNode;
}

export function ProtectedRoute({ allowedRoles, children }: ProtectedRouteProps) {
  const { user, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return (
      <div className="mx-auto max-w-md p-8">
        <LoadingState message="Verifying Mediciti session..." />
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/portal/login" state={{ from: location.pathname }} replace />;
  }

  if (!allowedRoles.includes(user.user_type)) {
    if (user.user_type === "stakeholder") {
      return <Navigate to="/portal/stakeholder/overview" replace />;
    }
    if (user.user_type === "doctor") {
      return <Navigate to="/portal/doctor/overview" replace />;
    }
    return <Navigate to="/" replace />;
  }

  return <>{children}</>;
}
