import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AuthProvider } from "../context/AuthContext";
import { AppRoutes } from "../App";
import { ProvenanceBadge } from "../components/ui/CommonUI";
import { ApiError, apiRequest, configureApiAuth } from "../services/apiClient";
import { getVisibleNavItems } from "../components/layout/AppLayout";

function makeTestJwt(role: "DISPATCHER" | "HOSPITAL_STAFF" | "ADMIN", sub = "user-1") {
  const header = btoa(JSON.stringify({ alg: "HS256", typ: "JWT" }));
  const payload = btoa(
    JSON.stringify({
      sub,
      role,
      exp: Math.floor(Date.now() / 1000) + 3600,
    })
  );
  return `${header}.${payload}.test-sig`;
}

describe("Stage 8A Frontend Foundation", () => {
  it("attaches Bearer token and handles 401, 403, and network errors in apiClient", async () => {
    const onUnauth = vi.fn();
    configureApiAuth(() => "my-jwt-token", onUnauth);

    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify({ status: "ok" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );

    await apiRequest("/health");
    const [, init] = fetchSpy.mock.calls[0];
    expect((init?.headers as Headers).get("Authorization")).toBe("Bearer my-jwt-token");

    // 401 triggers onUnauthorized
    fetchSpy.mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: "Unauthorized" }), { status: 401 })
    );
    await expect(apiRequest("/hospitals")).rejects.toMatchObject({
      isUnauthorized: true,
      status: 401,
    });
    expect(onUnauth).toHaveBeenCalledTimes(1);

    // 403 marks isForbidden
    fetchSpy.mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: "Forbidden" }), { status: 403 })
    );
    await expect(apiRequest("/simulation/run")).rejects.toMatchObject({
      isForbidden: true,
      status: 403,
    });

    // Network error
    fetchSpy.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    await expect(apiRequest("/health")).rejects.toBeInstanceOf(ApiError);

    fetchSpy.mockRestore();
  });

  it("renders data provenance labels for LIVE, MANUAL, SIMULATED, and STALE", () => {
    render(
      <div>
        <ProvenanceBadge source="LIVE" freshness="FRESH" />
        <ProvenanceBadge source="MANUAL" freshness="AGING" />
        <ProvenanceBadge source="SIMULATED" freshness="STALE" />
      </div>
    );

    expect(screen.getByText("LIVE")).toBeInTheDocument();
    expect(screen.getByText("MANUAL")).toBeInTheDocument();
    expect(screen.getByText("SIMULATED")).toBeInTheDocument();
    expect(screen.getByText("STALE")).toBeInTheDocument();
  });

  it("filters navigation visibility strictly by role", () => {
    const dispatcherLabels = getVisibleNavItems("DISPATCHER").map((i) => i.label);
    expect(dispatcherLabels).toContain("Dispatcher Overview");
    expect(dispatcherLabels).not.toContain("Admin Overview");
    expect(dispatcherLabels).not.toContain("Incoming Alerts");

    const staffLabels = getVisibleNavItems("HOSPITAL_STAFF").map((i) => i.label);
    expect(staffLabels).toContain("Incoming Alerts");
    expect(staffLabels).not.toContain("Dispatcher Overview");
    expect(staffLabels).not.toContain("System Monitoring");

    const adminLabels = getVisibleNavItems("ADMIN").map((i) => i.label);
    expect(adminLabels).toContain("Admin Overview");
    expect(adminLabels).toContain("System Monitoring");
  });

  it("redirects unauthenticated users to login and enforces role-based route protection", async () => {
    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/admin"]}>
          <AppRoutes />
        </MemoryRouter>
      </AuthProvider>
    );
    expect(
      screen.getByText(/Rapid Emergency Assessment & Coordination Hub/i)
    ).toBeInTheDocument();

    // Authenticated DISPATCHER attempting to visit /admin sees 403 Access Denied
    sessionStorage.setItem("singularity_access_token", makeTestJwt("DISPATCHER"));
    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/admin"]}>
          <AppRoutes />
        </MemoryRouter>
      </AuthProvider>
    );
    expect(await screen.findByText(/403 — Access Denied/i)).toBeInTheDocument();
  });

  it("completes login flow and renders responsive mobile navigation drawer", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ total: 0, items: [] }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );

    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/login"]}>
          <AppRoutes />
        </MemoryRouter>
      </AuthProvider>
    );

    const tokenBox = screen.getByLabelText(/Bearer JWT Token/i);
    fireEvent.change(tokenBox, { target: { value: makeTestJwt("HOSPITAL_STAFF", "nurse-1") } });
    fireEvent.click(screen.getByRole("button", { name: /Sign In/i }));

    await waitFor(() => {
      expect(screen.getByText(/Hospital Emergency Desk/i)).toBeInTheDocument();
    });

    // Open and close mobile navigation drawer
    fireEvent.click(screen.getByRole("button", { name: /Open navigation menu/i }));
    expect(screen.getByRole("button", { name: /Close navigation menu/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Close navigation menu/i }));

    fetchSpy.mockRestore();
  });
});
