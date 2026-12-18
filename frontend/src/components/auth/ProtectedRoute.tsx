import React from "react";
import { Navigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import type { UserRole } from "../../types/api";

export function defaultRouteForRole(role: UserRole): string {
  switch (role) {
    case "DISPATCHER":
      return "/dispatcher";
    case "HOSPITAL_STAFF":
      return "/hospital";
    case "AMBULANCE_CREW":
      return "/ambulance";
    case "ADMIN":
      return "/admin";
  }
}

export function ProtectedRoute({
  allowedRoles,
  children,
}: {
  allowedRoles?: UserRole[];
  children: React.ReactNode;
}) {
  const { isAuthenticated, user } = useAuth();

  if (!isAuthenticated || !user) {
    return <Navigate to="/login" replace />;
  }

  if (allowedRoles && !allowedRoles.includes(user.role)) {
    return <Navigate to="/unauthorized" replace />;
  }

  return <>{children}</>;
}
