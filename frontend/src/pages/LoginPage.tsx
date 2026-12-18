import React, { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { ShieldAlert } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { defaultRouteForRole } from "../components/auth/ProtectedRoute";
import { ApiError } from "../services/apiClient";

export function LoginPage() {
  const { isAuthenticated, user, loginWithToken } = useAuth();
  const navigate = useNavigate();
  const [tokenInput, setTokenInput] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (isAuthenticated && user) {
    return <Navigate to={defaultRouteForRole(user.role)} replace />;
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await loginWithToken(tokenInput);
      // AuthContext updates user; navigate happens on re-render or explicit redirect
      navigate("/", { replace: true });
    } catch (err) {
      if (err instanceof ApiError) {
        setError(
          err.isUnauthorized
            ? "Token rejected by backend (401 Unauthorized)."
            : err.message
        );
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Authentication failed.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-900 p-4">
      <div className="w-full max-w-md rounded-xl border border-slate-700 bg-white p-6 shadow-2xl">
        <div className="flex items-center gap-2 text-blue-700">
          <ShieldAlert className="h-6 w-6" />
          <span className="text-xs font-bold uppercase tracking-widest">
            R.E.A.C.H
          </span>
        </div>
        <h1 className="mt-2 text-xl font-bold text-slate-900">
          Rapid Emergency Assessment &amp; Coordination Hub
        </h1>
        <p className="mt-1 text-xs text-slate-600">
          Authenticate using a backend-issued HS256 JWT Bearer token (
          <code className="rounded bg-slate-100 px-1">DISPATCHER</code>,{" "}
          <code className="rounded bg-slate-100 px-1">HOSPITAL_STAFF</code>, or{" "}
          <code className="rounded bg-slate-100 px-1">ADMIN</code>).
        </p>

        {error ? (
          <div
            role="alert"
            className="mt-4 rounded-md border border-red-200 bg-red-50 p-3 text-xs text-red-800"
          >
            {error}
          </div>
        ) : null}

        <form onSubmit={handleSubmit} className="mt-4 space-y-4">
          <div>
            <label
              htmlFor="jwt-token"
              className="block text-xs font-semibold uppercase tracking-wider text-slate-700"
            >
              Bearer JWT Token
            </label>
            <textarea
              id="jwt-token"
              rows={4}
              required
              value={tokenInput}
              onChange={(e) => setTokenInput(e.target.value)}
              placeholder="Paste backend-signed JWT token..."
              className="mt-1 w-full rounded-md border border-slate-300 p-2.5 font-mono text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>
          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-md bg-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800 disabled:opacity-60"
          >
            {submitting ? "Verifying token..." : "Sign In"}
          </button>
        </form>

        <p className="mt-4 border-t border-slate-200 pt-3 text-[11px] text-slate-500">
          Decision-support prototype only. Backend authorization remains authoritative.
        </p>
      </div>
    </div>
  );
}
