import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { AppLayout } from "./components/layout/AppLayout";
import {
  ProtectedRoute,
  defaultRouteForRole,
} from "./components/auth/ProtectedRoute";
import { LoginPage } from "./pages/LoginPage";
import {
  DispatcherCasesPage,
  DispatcherOverviewPage,
} from "./pages/dispatcher/DispatcherPages";
import { DispatcherMatchingPage } from "./pages/dispatcher/DispatcherMatchingPage";
import {
  DispatcherAlertsPage,
  DispatcherReroutingPage,
  DispatcherRoutesPage,
} from "./pages/dispatcher/DispatcherAlertsAndReroutingPages";
import {
  HospitalDashboardPage,
  HospitalIncomingAlertsPage,
} from "./pages/hospital/HospitalPages";
import { HospitalReadinessPage } from "./pages/hospital/HospitalReadinessPage";
import { AmbulanceDashboardPage } from "./pages/ambulance/AmbulanceDashboardPage";
import { AdminOverviewPage, AdminSystemPage } from "./pages/admin/AdminPages";

function HomeRedirect() {
  const { isAuthenticated, user } = useAuth();
  if (!isAuthenticated || !user) return <Navigate to="/login" replace />;
  return <Navigate to={defaultRouteForRole(user.role)} replace />;
}

function UnauthorizedPage() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 p-6">
      <div className="max-w-md rounded-lg border border-red-200 bg-white p-6 text-center shadow-sm">
        <h1 className="text-lg font-bold text-red-700">403 — Access Denied</h1>
        <p className="mt-2 text-sm text-slate-600">
          Your role is not authorized to view this page.
        </p>
      </div>
    </div>
  );
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/unauthorized" element={<UnauthorizedPage />} />
      <Route path="/" element={<HomeRedirect />} />

      <Route
        element={
          <ProtectedRoute>
            <AppLayout />
          </ProtectedRoute>
        }
      >
        <Route
          path="/dispatcher"
          element={
            <ProtectedRoute allowedRoles={["DISPATCHER", "ADMIN"]}>
              <DispatcherOverviewPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/dispatcher/cases"
          element={
            <ProtectedRoute allowedRoles={["DISPATCHER", "ADMIN"]}>
              <DispatcherCasesPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/dispatcher/matching"
          element={
            <ProtectedRoute allowedRoles={["DISPATCHER", "ADMIN"]}>
              <DispatcherMatchingPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/dispatcher/routes"
          element={
            <ProtectedRoute allowedRoles={["DISPATCHER", "ADMIN"]}>
              <DispatcherRoutesPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/dispatcher/alerts"
          element={
            <ProtectedRoute allowedRoles={["DISPATCHER", "ADMIN"]}>
              <DispatcherAlertsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/dispatcher/rerouting"
          element={
            <ProtectedRoute allowedRoles={["DISPATCHER", "ADMIN"]}>
              <DispatcherReroutingPage />
            </ProtectedRoute>
          }
        />

        <Route
          path="/hospital"
          element={
            <ProtectedRoute allowedRoles={["HOSPITAL_STAFF", "ADMIN"]}>
              <HospitalDashboardPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/hospital/incoming"
          element={
            <ProtectedRoute allowedRoles={["HOSPITAL_STAFF", "ADMIN"]}>
              <HospitalIncomingAlertsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/hospital/readiness"
          element={
            <ProtectedRoute allowedRoles={["HOSPITAL_STAFF", "ADMIN"]}>
              <HospitalReadinessPage />
            </ProtectedRoute>
          }
        />

        <Route
          path="/ambulance"
          element={
            <ProtectedRoute allowedRoles={["AMBULANCE_CREW", "ADMIN"]}>
              <AmbulanceDashboardPage />
            </ProtectedRoute>
          }
        />

        <Route
          path="/admin"
          element={
            <ProtectedRoute allowedRoles={["ADMIN"]}>
              <AdminOverviewPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/admin/hospitals"
          element={
            <ProtectedRoute allowedRoles={["ADMIN"]}>
              <AdminOverviewPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/admin/system"
          element={
            <ProtectedRoute allowedRoles={["ADMIN"]}>
              <AdminSystemPage />
            </ProtectedRoute>
          }
        />
      </Route>
    </Routes>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </AuthProvider>
  );
}
