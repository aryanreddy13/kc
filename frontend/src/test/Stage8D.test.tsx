import React from "react";
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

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

function makeAmbulanceJwt(caseId = "case-1") {
  const header = btoa(JSON.stringify({ alg: "HS256", typ: "JWT" }));
  const payload = btoa(
    JSON.stringify({
      sub: "amb-crew-1",
      role: "AMBULANCE_CREW",
      case_id: caseId,
      exp: Math.floor(Date.now() / 1000) + 3600,
    })
  );
  return `${header}.${payload}.sig`;
}

const SAMPLE_ALERT = {
  id: "al-1",
  case_id: "case-1",
  hospital_id: "h-1",
  status: "ACKNOWLEDGED",
  priority: "CRITICAL",
  preparation_status: "PREPARING",
  notification_mode: "SIMULATED",
  delivery_status: "SIMULATED",
  external_message_id: "sim-1",
  payload_snapshot: {
    patient: {
      case_ref: "CASE-AMB-101",
      emergency_category: "CARDIAC_EMERGENCY",
      severity: "CRITICAL",
      consciousness_status: "ALERT",
      breathing_status: "LABORED",
    },
    ambulance: {
      ambulance_ref: "AMB-MUM-07",
      pickup_location: { lat: 19.0178, lon: 72.8478 },
      estimated_arrival_minutes: 14,
      route_distance_meters: 5200,
    },
    hospital_preparation: {
      required_specialists: ["Cardiologist"],
      required_equipment_infrastructure: ["ECG", "ICU Bed"],
    },
    recommendation: {
      suitability_score: 88.5,
      eligibility_status: "ELIGIBLE",
      selection_reasons: ["Colaba Maritime has confirmed Cardiology and 5 ICU beds."],
      data_source: "SIMULATED",
      data_freshness: "FRESH",
    },
  },
  sent_at: "2026-12-18T14:00:00Z",
  acknowledged_at: "2026-12-18T14:00:30Z",
  expires_at: "2026-12-18T14:05:00Z",
  created_at: "2026-12-18T14:00:00Z",
};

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
    available_icu_beds: 5,
    available_emergency_beds: 8,
    data_source: "SIMULATED",
    data_freshness: "FRESH",
    confirmation_status: "CONFIRMED",
  },
};

const SAMPLE_ROUTE = {
  id: "rt-1",
  hospital_id: "h-1",
  origin_lat: 19.0178,
  origin_lon: 72.8478,
  dest_lat: 18.91,
  dest_lon: 72.82,
  distance_meters: 5200,
  baseline_eta_minutes: 12,
  weather_penalty_minutes: 2,
  adjusted_eta_minutes: 14,
  routing_source: "OSRM_LIVE",
  is_routing_fallback: false,
  weather_source: "OPEN_METEO_LIVE",
  weather_risk_level: "MODERATE",
  flood_corridors_crossed: [],
  route_geojson: { type: "LineString", coordinates: [[72.84, 19.01], [72.82, 18.91]] },
  warnings: [],
  traffic_awareness_note: "OSRM baseline driving duration is NOT live traffic-aware.",
  flood_heuristic_note: "Open-Meteo rainfall corridor penalties are heuristics.",
};

describe("Stage 8D Ambulance Crew Dashboard", () => {
  it("renders destination, patient summary, explainability, pre-alert status, pending reroute, and route disclosures", async () => {
    sessionStorage.setItem("singularity_access_token", makeAmbulanceJwt("case-1"));
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.includes("/alerts/pre-alerts")) {
        return Promise.resolve(
          new Response(JSON.stringify({ total: 1, items: [SAMPLE_ALERT] }), { status: 200 })
        );
      }
      if (url.includes("/hospitals/h-1")) {
        return Promise.resolve(new Response(JSON.stringify(SAMPLE_HOSPITAL), { status: 200 }));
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
                trigger_reason: "ICU dropped",
                explanation: "Proposed: Powai Hospital. Awaiting dispatcher approval.",
                approval_status: "PENDING_APPROVAL",
                created_at: "2026-12-18T14:02:00Z",
              },
            ]),
            { status: 200 }
          )
        );
      }
      if (url.includes("/routing/estimate")) {
        return Promise.resolve(new Response(JSON.stringify(SAMPLE_ROUTE), { status: 200 }));
      }
      return Promise.resolve(new Response(JSON.stringify({}), { status: 404 }));
    });

    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/ambulance"]}>
          <AppRoutes />
        </MemoryRouter>
      </AuthProvider>
    );

    expect(
      await screen.findByText(/CASE-AMB-101 — CARDIAC_EMERGENCY \(CRITICAL\)/)
    ).toBeInTheDocument();
    expect(screen.getByText(/Colaba Maritime has confirmed Cardiology/i)).toBeInTheDocument();
    expect(screen.getByText("ACKNOWLEDGED")).toBeInTheDocument();
    expect(screen.getByText(/REROUTE PROPOSED — AWAITING DISPATCHER APPROVAL/i)).toBeInTheDocument();
    expect(screen.getByText(/NOT live traffic-aware/i)).toBeInTheDocument();
    expect(screen.getByText("CONNECTED")).toBeInTheDocument();

    // Refresh route button triggers /routing/estimate
    fireEvent.click(screen.getByRole("button", { name: /Refresh Route/i }));
    expect(fetchSpy).toHaveBeenCalledWith(
      expect.stringContaining("/routing/estimate"),
      expect.anything()
    );

    fetchSpy.mockRestore();
  });

  it("displays stale cached data warning when network fails after prior sync", async () => {
    sessionStorage.setItem("singularity_access_token", makeAmbulanceJwt("case-1"));
    sessionStorage.setItem(
      "singularity_ambulance_cache_case-1",
      JSON.stringify({
        syncedAt: "2026-12-18T14:00:00Z",
        activeAlert: SAMPLE_ALERT,
        hospital: SAMPLE_HOSPITAL,
        route: SAMPLE_ROUTE,
        reroutes: [],
      })
    );

    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockRejectedValue(new TypeError("Connection lost"));

    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/ambulance"]}>
          <AppRoutes />
        </MemoryRouter>
      </AuthProvider>
    );

    expect(await screen.findByRole("alert")).toHaveTextContent(
      /STALE CACHED DATA WARNING/i
    );
    expect(screen.getByText("OFFLINE / CACHED")).toBeInTheDocument();
    expect(screen.getByText(/CASE-AMB-101/i)).toBeInTheDocument();

    fetchSpy.mockRestore();
  });

  it("blocks ambulance crew from dispatcher and hospital staff routes", async () => {
    sessionStorage.setItem("singularity_access_token", makeAmbulanceJwt("case-1"));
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
