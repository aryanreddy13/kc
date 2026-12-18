import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { configureApiAuth } from "../services/apiClient";
import { decodeJwtPayload } from "../services/authService";
import { alertService, hospitalService } from "../services/domainServices";
import type { AuthUser } from "../types/api";

const TOKEN_STORAGE_KEY = "singularity_access_token";

interface AuthContextValue {
  token: string | null;
  user: AuthUser | null;
  isAuthenticated: boolean;
  loginWithToken: (jwtToken: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [token, setToken] = useState<string | null>(() => {
    const saved = sessionStorage.getItem(TOKEN_STORAGE_KEY);
    if (!saved) return null;
    try {
      decodeJwtPayload(saved);
      return saved;
    } catch {
      sessionStorage.removeItem(TOKEN_STORAGE_KEY);
      return null;
    }
  });

  const [user, setUser] = useState<AuthUser | null>(() => {
    if (!token) return null;
    try {
      return decodeJwtPayload(token);
    } catch {
      return null;
    }
  });

  const logout = useCallback(() => {
    sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    setToken(null);
    setUser(null);
  }, []);

  useEffect(() => {
    configureApiAuth(() => token, logout);
  }, [token, logout]);

  const loginWithToken = useCallback(async (jwtToken: string) => {
    const trimmed = jwtToken.trim();
    const parsedUser = decodeJwtPayload(trimmed);

    // Temporarily configure token to verify signature & acceptance against backend
    configureApiAuth(() => trimmed);
    if (parsedUser.role === "AMBULANCE_CREW") {
      await alertService.listPreAlerts();
    } else {
      await hospitalService.listHospitals();
    }

    sessionStorage.setItem(TOKEN_STORAGE_KEY, trimmed);
    setToken(trimmed);
    setUser(parsedUser);
  }, []);

  return (
    <AuthContext.Provider
      value={{
        token,
        user,
        isAuthenticated: Boolean(token && user),
        loginWithToken,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return ctx;
}
