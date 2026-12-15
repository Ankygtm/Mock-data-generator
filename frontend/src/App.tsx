import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./features/auth/AuthContext";
import { LoginPage } from "./features/auth/LoginPage";
import { ProtectedRoute } from "./features/auth/ProtectedRoute";
import { PortalLayout } from "./features/portal/PortalLayout";
import { DoctorOpdVisitsPage } from "./features/portal/doctor/DoctorOpdVisitsPage";
import { DoctorOverviewPage } from "./features/portal/doctor/DoctorOverviewPage";
import { DoctorPatientLookupPage } from "./features/portal/doctor/DoctorPatientLookupPage";
import { StakeholderOpdVisitsPage } from "./features/portal/stakeholder/StakeholderOpdVisitsPage";
import { StakeholderOverviewPage } from "./features/portal/stakeholder/StakeholderOverviewPage";
import { HomePage } from "./features/public/HomePage";
import { PublicLayout } from "./features/public/PublicLayout";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: 1,
    },
  },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            {/* Public Client-Facing Mediciti Website */}
            <Route element={<PublicLayout />}>
              <Route path="/" element={<HomePage />} />
            </Route>

            {/* Auth */}
            <Route path="/login" element={<LoginPage />} />
            <Route path="/portal/login" element={<LoginPage />} />

            {/* Stakeholder Portal */}
            <Route
              path="/portal/stakeholder"
              element={
                <ProtectedRoute allowedRoles={["stakeholder"]}>
                  <PortalLayout />
                </ProtectedRoute>
              }
            >
              <Route index element={<Navigate to="overview" replace />} />
              <Route path="overview" element={<StakeholderOverviewPage />} />
              <Route path="opd-visits" element={<StakeholderOpdVisitsPage />} />
              {/* Rendered persistently inside PortalLayout so tab switching never reloads the iframe */}
              <Route path="ai-assistant" element={null} />
            </Route>

            {/* Doctor Portal */}
            <Route
              path="/portal/doctor"
              element={
                <ProtectedRoute allowedRoles={["doctor"]}>
                  <PortalLayout />
                </ProtectedRoute>
              }
            >
              <Route index element={<Navigate to="overview" replace />} />
              <Route path="overview" element={<DoctorOverviewPage />} />
              <Route path="opd-visits" element={<DoctorOpdVisitsPage />} />
              <Route path="patients" element={<DoctorPatientLookupPage />} />
              {/* Rendered persistently inside PortalLayout so tab switching never reloads the iframe */}
              <Route path="ai-assistant" element={null} />
            </Route>

            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

export default App;
