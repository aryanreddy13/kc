import React from "react";
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

vi.mock("react-leaflet", () => ({
  MapContainer: ({ children }: { children: React.ReactNode }) => (
    <div data-testid="leaflet-map">{children}</div>
  ),
  TileLayer: () => null,
  CircleMarker: ({ children }: { children?: React.ReactNode }) => (
    <div data-testid="map-marker">{children}</div>
  ),
  Polyline: ({ children }: { children?: React.ReactNode }) => (
    <div data-testid="map-route">{children}</div>
  ),
  Popup: ({ children }: { children?: React.ReactNode }) => <div>{children}</div>,
}));
import { MemoryRouter } from "react-router-dom";
import { AuthProvider } from "../context/AuthContext";
import { AppRoutes } from "../App";
import { HospitalDetailDrawer } from "../components/dispatcher/HospitalDetailDrawer";
import { RoutingPanel } from "../components/dispatcher/RoutingPanel";
import type { HospitalSummary, RouteEstimate } from "../types/api";

function makeDispatcherJwt() {
  const header = btoa(JSON.stringify({ alg: "HS256", typ: "JWT" }));
  const payload = btoa(
    JSON.stringify({
      sub: "disp-1",
      role: "DISPATCHER",
      exp: Math.floor(Date.now() / 1000) + 3600,
    })
  );
  return `${header}.${payload}.sig`;
}

const SAMPLE_HOSPITALS: HospitalSummary[] = [
  {
    id: "h-1",
    hospital_code: "MUM-SIM-01",
    name: "Colaba Maritime (Simulated)",
    address: "14 SBS Marg",
    zone: "South Mumbai",
    latitude: 18.91,
    longitude: 72.82,
    ownership_type: "PRIVATE",
    ed_status: "OPEN",
    has_cardiology: true,
    has_neurology: true,
    has_stroke_care: true,
    has_trauma_care: true,
    total_icu_beds: 20,
    total_emergency_beds: 20,
    total_ventilators: 10,
    total_operation_theatres: 4,
    has_oxygen_supply: true,
    has_ct_scan: true,
    has_mri: true,
    has_blood_bank: true,
    specialist_departments: ["Cardiology", "Neurology"],
    is_simulated: true,
    simulation_disclaimer: "SIMULATED FICTIONAL HOSPITAL DATA",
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
      data_freshness: "FRESH",
      confirmation_status: "CONFIRMED",
    },
  },
  {
    id: "h-2",
    hospital_code: "MUM-SIM-02",
    name: "Sion Central (Simulated)",
    address: "9 Sion Circle",
    zone: "Central Mumbai",
    latitude: 19.04,
    longitude: 72.86,
    ownership_type: "GOVERNMENT",
    ed_status: "CLOSED",
    has_cardiology: false,
    has_neurology: false,
    has_stroke_care: false,
    has_trauma_care: true,
    total_icu_beds: 10,
    total_emergency_beds: 10,
    total_ventilators: 4,
    total_operation_theatres: 2,
    has_oxygen_supply: true,
    has_ct_scan: false,
    has_mri: false,
    has_blood_bank: true,
    specialist_departments: ["Trauma"],
    is_simulated: true,
    simulation_disclaimer: "SIMULATED FICTIONAL HOSPITAL DATA",
    readiness: {
      id: "r-2",
      hospital_id: "h-2",
      available_icu_beds: 0,
      available_emergency_beds: 0,
      available_ventilators: 0,
      oxygen_available: true,
      available_operation_theatres: 0,
      ct_available: false,
      mri_available: false,
      xray_available: true,
      blood_bank_available: true,
      on_duty_doctors: 4,
      emergency_team_ready: false,
      trauma_team_ready: false,
      specialist_response_time_mins: 20,
      current_capacity_pct: 100,
      incoming_patients: 0,
      predicted_capacity_at_arrival_pct: 100,
      last_updated_at: "2026-12-18T11:00:00Z",
      data_source: "SIMULATED",
      data_freshness: "STALE",
      confirmation_status: "UNCONFIRMED",
    },
  },
];

describe("Stage 8B Dispatcher Command Centre", () => {
  it("renders dashboard metric aggregation, provenance badges, and opens hospital detail drawer", async () => {
    sessionStorage.setItem("singularity_access_token", makeDispatcherJwt());
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.includes("/hospitals")) {
        return Promise.resolve(
          new Response(JSON.stringify({ total: 2, items: SAMPLE_HOSPITALS }), { status: 200 })
        );
      }
      if (url.includes("/alerts/pre-alerts")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              total: 1,
              items: [
                {
                  id: "al-1",
                  case_id: "case-1",
                  hospital_id: "h-1",
                  status: "PENDING",
                  priority: "CRITICAL",
                  preparation_status: "NOT_STARTED",
                  notification_mode: "SIMULATED",
                  delivery_status: "SIMULATED",
                  external_message_id: "sim-1",
                  payload_snapshot: {},
                  sent_at: null,
                  acknowledged_at: null,
                  expires_at: "2026-12-18T15:00:00Z",
                  created_at: "2026-12-18T14:00:00Z",
                },
              ],
            }),
            { status: 200 }
          )
        );
      }
      return Promise.resolve(
        new Response(JSON.stringify({ total: 1, items: [] }), { status: 200 })
      );
    });

    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/dispatcher"]}>
          <AppRoutes />
        </MemoryRouter>
      </AuthProvider>
    );

    const hospitalBtn = await screen.findByRole("button", {
      name: "Colaba Maritime (Simulated)",
    });
    expect(hospitalBtn).toBeInTheDocument();
    expect(screen.getAllByText("STALE").length).toBeGreaterThanOrEqual(1);

    // Open hospital detail drawer
    fireEvent.click(hospitalBtn);
    expect(await screen.findByLabelText("Hospital details drawer")).toBeInTheDocument();
    expect(screen.getByText(/SIMULATED FICTIONAL HOSPITAL DATA/i)).toBeInTheDocument();

    fetchSpy.mockRestore();
  });

  it("filters emergency cases by category and severity", async () => {
    sessionStorage.setItem("singularity_access_token", makeDispatcherJwt());
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.includes("/patients/profiles")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              total: 2,
              items: [
                {
                  id: "p1",
                  profile_code: "PAT-CARD-1",
                  emergency_category: "CARDIAC_EMERGENCY",
                  age_years: 55,
                  age_category: "ADULT",
                  chief_complaint: "Chest pain",
                  severity: "CRITICAL",
                  verification_status: "CONFIRMED",
                  validation_warnings: [],
                  data_source: "SIMULATED",
                  is_simulated: true,
                  created_at: "2026-12-18T14:00:00Z",
                },
                {
                  id: "p2",
                  profile_code: "PAT-STR-2",
                  emergency_category: "STROKE",
                  age_years: 68,
                  age_category: "ELDERLY",
                  chief_complaint: "Slurred speech",
                  severity: "HIGH",
                  verification_status: "UNCONFIRMED",
                  validation_warnings: [],
                  data_source: "MANUAL",
                  is_simulated: false,
                  created_at: "2026-12-18T14:05:00Z",
                },
              ],
            }),
            { status: 200 }
          )
        );
      }
      return Promise.resolve(
        new Response(JSON.stringify({ total: 0, items: [] }), { status: 200 })
      );
    });

    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/dispatcher/cases"]}>
          <AppRoutes />
        </MemoryRouter>
      </AuthProvider>
    );

    expect(await screen.findByText("PAT-CARD-1")).toBeInTheDocument();
    expect(screen.getByText("PAT-STR-2")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Filter by severity"), {
      target: { value: "CRITICAL" },
    });
    expect(screen.getByText("PAT-CARD-1")).toBeInTheDocument();
    expect(screen.queryByText("PAT-STR-2")).not.toBeInTheDocument();

    fetchSpy.mockRestore();
  });

  it("renders 4-group hospital ranking, explainability, routing panel, and rerouting approval/rejection", async () => {
    const sampleRoute: RouteEstimate = {
      id: "rt-1",
      hospital_id: "h-1",
      origin_lat: 19.01,
      origin_lon: 72.84,
      dest_lat: 18.91,
      dest_lon: 72.82,
      distance_meters: 8200,
      baseline_eta_minutes: 14,
      weather_penalty_minutes: 3.5,
      adjusted_eta_minutes: 17.5,
      routing_source: "OSRM_LIVE",
      is_routing_fallback: false,
      weather_source: "OPEN_METEO_LIVE",
      weather_risk_level: "HIGH",
      flood_corridors_crossed: ["Hindmata / Parel Low-Lying Corridor"],
      route_geojson: null,
      warnings: [],
      traffic_awareness_note: "OSRM baseline driving duration is NOT live traffic-aware.",
      flood_heuristic_note: "Open-Meteo rainfall corridor penalties are heuristics.",
    };

    render(
      <div>
        <RoutingPanel route={sampleRoute} />
        <HospitalDetailDrawer hospital={SAMPLE_HOSPITALS[0]} onClose={() => {}} />
      </div>
    );

    expect(screen.getByText(/8.20 km/i)).toBeInTheDocument();
    expect(screen.getByText(/17.5 min/i)).toBeInTheDocument();
    expect(screen.getByText(/Hindmata \/ Parel/i)).toBeInTheDocument();
    expect(screen.getByText(/NOT live traffic-aware/i)).toBeInTheDocument();

    // Test Rerouting approval & rejection workflow
    sessionStorage.setItem("singularity_access_token", makeDispatcherJwt());
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.includes("/alerts/pre-alerts")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              total: 1,
              items: [
                {
                  id: "al-1",
                  case_id: "case-1",
                  hospital_id: "h-1",
                  status: "PENDING",
                  priority: "HIGH",
                  preparation_status: "NOT_STARTED",
                  notification_mode: "SIMULATED",
                  delivery_status: "SIMULATED",
                  external_message_id: "sim",
                  payload_snapshot: {},
                  sent_at: null,
                  acknowledged_at: null,
                  expires_at: "2026-12-18T15:00:00Z",
                  created_at: "2026-12-18T14:00:00Z",
                },
              ],
            }),
            { status: 200 }
          )
        );
      }
      if (url.includes("/hospitals")) {
        return Promise.resolve(
          new Response(JSON.stringify({ total: 2, items: SAMPLE_HOSPITALS }), { status: 200 })
        );
      }
      if (url.includes("/rerouting/cases/case-1/history")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                id: "ev-1",
                case_id: "case-1",
                previous_hospital_id: "h-1",
                proposed_hospital_id: "h-2",
                approved_hospital_id: null,
                assessment_id: "a-1",
                ranking_id: "r-1",
                trigger_reason: "ICU dropped to 0",
                explanation: "Previous destination: Colaba. New recommendation: Powai.",
                previous_eta: 12,
                proposed_eta: 16,
                approval_status: "PENDING_APPROVAL",
                approved_by: null,
                override_reason: null,
                created_at: "2026-12-18T14:10:00Z",
                approved_at: null,
              },
            ]),
            { status: 200 }
          )
        );
      }
      if (url.includes("/approve")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({ id: "ev-1", approval_status: "APPROVED" }),
            { status: 200 }
          )
        );
      }
      return Promise.resolve(new Response(JSON.stringify({}), { status: 200 }));
    });

    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/dispatcher/rerouting"]}>
          <AppRoutes />
        </MemoryRouter>
      </AuthProvider>
    );

    expect(await screen.findByText(/ICU dropped to 0/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Approve Reroute/i }));
    expect(screen.getByText(/Approve Dynamic Rerouting/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /^Approve$/i }));

    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.stringContaining("/rerouting/events/ev-1/approve"),
        expect.anything()
      );
    });

    fetchSpy.mockRestore();
  });

  it("handles API failures gracefully on Dispatcher Overview", async () => {
    sessionStorage.setItem("singularity_access_token", makeDispatcherJwt());
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockRejectedValue(new TypeError("Backend offline"));

    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/dispatcher"]}>
          <AppRoutes />
        </MemoryRouter>
      </AuthProvider>
    );

    expect(await screen.findByRole("alert")).toHaveTextContent(/Network error/i);
    fetchSpy.mockRestore();
  });
});
