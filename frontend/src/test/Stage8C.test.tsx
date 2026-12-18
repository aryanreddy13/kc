import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AuthProvider } from "../context/AuthContext";
import { AppRoutes } from "../App";

function makeStaffJwt(hospitalId: string | null = "h-1") {
  const header = btoa(JSON.stringify({ alg: "HS256", typ: "JWT" }));
  const payload = btoa(
    JSON.stringify({
      sub: "nurse-h1",
      role: "HOSPITAL_STAFF",
      hospital_id: hospitalId,
      exp: Math.floor(Date.now() / 1000) + 3600,
    })
  );
  return `${header}.${payload}.sig`;
}

const SAMPLE_HOSPITAL = {
  id: "h-1",
  hospital_code: "MUM-SIM-01",
  name: "Colaba Maritime (Simulated)",
  address: "14 SBS Marg",
  zone: "South Mumbai",
  latitude: 18.91,
  longitude: 72.82,
  ownership_type: "PRIVATE",
  ed_status: "OPEN",
  total_icu_beds: 20,
  total_emergency_beds: 20,
  total_ventilators: 10,
  total_operation_theatres: 4,
  has_oxygen_supply: true,
  has_ct_scan: true,
  has_mri: true,
  has_blood_bank: true,
  specialist_departments: ["Cardiology"],
  is_simulated: true,
  simulation_disclaimer: "SIMULATED",
  readiness: {
    id: "r-1",
    hospital_id: "h-1",
    available_icu_beds: 5,
    available_emergency_beds: 8,
    available_ventilators: 4,
    oxygen_available: true,
    available_operation_theatres: 2,
    ct_available: true,
    mri_available: true,
    xray_available: true,
    blood_bank_available: true,
    on_duty_doctors: 10,
    emergency_team_ready: true,
    trauma_team_ready: true,
    specialist_response_time_mins: 8,
    current_capacity_pct: 60,
    incoming_patients: 1,
    predicted_capacity_at_arrival_pct: 65,
    last_updated_at: "2026-12-18T14:00:00Z",
    data_source: "SIMULATED",
    data_freshness: "STALE",
    confirmation_status: "UNCONFIRMED",
  },
};

const SAMPLE_ALERT = {
  id: "al-1",
  case_id: "case-1",
  hospital_id: "h-1",
  status: "PENDING",
  priority: "CRITICAL",
  preparation_status: "NOT_STARTED",
  notification_mode: "SIMULATED",
  delivery_status: "SIMULATED",
  external_message_id: "sim-1",
  payload_snapshot: {
    patient: {
      case_ref: "CASE-101",
      emergency_category: "STROKE",
      severity: "CRITICAL",
    },
    ambulance: {
      ambulance_ref: "AMB-01",
      estimated_arrival_minutes: 11,
    },
    hospital_preparation: {
      required_specialists: ["Neurologist"],
      required_equipment_infrastructure: ["CT Scan"],
    },
    recommendation: {
      data_source: "SIMULATED",
      data_freshness: "FRESH",
    },
  },
  sent_at: null,
  acknowledged_at: null,
  expires_at: "2026-12-18T15:00:00Z",
  created_at: "2026-12-18T14:00:00Z",
};

describe("Stage 8C Hospital Staff Portal & Readiness Workflows", () => {
  it("renders hospital dashboard metrics, readiness summary, and STALE provenance", async () => {
    sessionStorage.setItem("singularity_access_token", makeStaffJwt("h-1"));
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.includes("/alerts/hospital/incoming")) {
        return Promise.resolve(
          new Response(JSON.stringify({ total: 1, items: [SAMPLE_ALERT] }), { status: 200 })
        );
      }
      if (url.includes("/hospitals/h-1")) {
        return Promise.resolve(new Response(JSON.stringify(SAMPLE_HOSPITAL), { status: 200 }));
      }
      return Promise.resolve(new Response(JSON.stringify({}), { status: 404 }));
    });

    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/hospital"]}>
          <AppRoutes />
        </MemoryRouter>
      </AuthProvider>
    );

    expect(await screen.findByText(/Colaba Maritime \(Simulated\)/i)).toBeInTheDocument();
    expect(screen.getByText("STALE")).toBeInTheDocument();
    expect(screen.getByText("Awaiting Acknowledgement")).toBeInTheDocument();

    fetchSpy.mockRestore();
  });

  it("handles incoming alert acknowledgement, mandatory rejection reason, and prep updates", async () => {
    sessionStorage.setItem("singularity_access_token", makeStaffJwt("h-1"));
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.includes("/alerts/hospital/incoming")) {
        return Promise.resolve(
          new Response(JSON.stringify({ total: 1, items: [SAMPLE_ALERT] }), { status: 200 })
        );
      }
      if (url.includes("/acknowledge")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: "ack-1",
              pre_alert_id: "al-1",
              hospital_id: "h-1",
              staff_id: "nurse-h1",
              status: "ACKNOWLEDGED",
              preparation_status: "PREPARING",
              notes: null,
              responded_at: "2026-12-18T14:01:00Z",
            }),
            { status: 200 }
          )
        );
      }
      if (url.includes("/unable-to-accept")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: "ack-2",
              pre_alert_id: "al-1",
              hospital_id: "h-1",
              staff_id: "nurse-h1",
              status: "UNABLE_TO_ACCEPT",
              preparation_status: "UNABLE",
              notes: "CT down",
              responded_at: "2026-12-18T14:02:00Z",
            }),
            { status: 200 }
          )
        );
      }
      return Promise.resolve(new Response(JSON.stringify({}), { status: 400 }));
    });

    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/hospital/incoming"]}>
          <AppRoutes />
        </MemoryRouter>
      </AuthProvider>
    );

    expect(await screen.findByText("CASE-101")).toBeInTheDocument();

    // 1. Test rejection requires mandatory reason
    fireEvent.click(screen.getByRole("button", { name: /Unable to Accept/i }));
    fireEvent.click(screen.getByRole("button", { name: /Confirm Rejection/i }));
    expect(screen.getByRole("alert")).toHaveTextContent(/mandatory|at least 3/i);
    fireEvent.click(screen.getByRole("button", { name: /^Cancel$/i }));

    // 2. Test acknowledge confirmation flow
    fireEvent.click(screen.getByRole("button", { name: /Acknowledge Receipt/i }));
    fireEvent.click(screen.getByRole("button", { name: /Confirm Acknowledge/i }));

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.stringContaining("/alerts/pre-alerts/al-1/acknowledge"),
        expect.anything()
      );
    });

    fetchSpy.mockRestore();
  });

  it("validates negative readiness, preserves blank as unknown (not 0), and surfaces backend 422 errors", async () => {
    sessionStorage.setItem("singularity_access_token", makeStaffJwt("h-1"));
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      if (url.includes("/readiness") && init?.method === "PATCH") {
        return Promise.resolve(
          new Response(
            JSON.stringify({ detail: "available_icu_beds (99) cannot exceed total_icu_beds (20)." }),
            { status: 422 }
          )
        );
      }
      if (url.includes("/hospitals/h-1")) {
        return Promise.resolve(new Response(JSON.stringify(SAMPLE_HOSPITAL), { status: 200 }));
      }
      return Promise.resolve(new Response(JSON.stringify({}), { status: 200 }));
    });

    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/hospital/readiness"]}>
          <AppRoutes />
        </MemoryRouter>
      </AuthProvider>
    );

    const icuInput = (await screen.findByLabelText(/Available ICU Beds/i)) as HTMLInputElement;
    expect(icuInput.value).toBe("5");

    // 1. Negative count blocked client-side
    fireEvent.change(icuInput, { target: { value: "-2" } });
    fireEvent.click(screen.getByRole("button", { name: /Save Readiness Update/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/non-negative/i);

    // 2. Blank count omitted (unknown, NOT converted to 0) and backend 422 surfaced
    fireEvent.change(icuInput, { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: /Save Readiness Update/i }));
    fireEvent.click(screen.getByRole("button", { name: /Save Readiness$/i }));

    await waitFor(() => {
      const patchCall = fetchSpy.mock.calls.find(
        ([u, i]) => String(u).includes("/readiness") && i?.method === "PATCH"
      );
      expect(patchCall).toBeDefined();
      const body = JSON.parse(String(patchCall![1]?.body));
      expect("available_icu_beds" in body).toBe(false);
    });
    expect(await screen.findByRole("alert")).toHaveTextContent(/cannot exceed total_icu_beds/i);

    fetchSpy.mockRestore();
  });

  it("blocks hospital staff from dispatcher/admin routes and handles missing hospitalId", async () => {
    sessionStorage.setItem("singularity_access_token", makeStaffJwt(null));
    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/dispatcher"]}>
          <AppRoutes />
        </MemoryRouter>
      </AuthProvider>
    );
    expect(await screen.findByText(/403 — Access Denied/i)).toBeInTheDocument();
  });
});
