import { apiRequest } from "./apiClient";
import type {
  AssessmentResponse,
  BatchRoutingResponse,
  EscalationEvent,
  HealthStatus,
  HospitalListResponse,
  HospitalRankingResponse,
  HospitalSummary,
  PatientProfile,
  PatientProfileListResponse,
  PreAlert,
  PreAlertListResponse,
  RerouteEvent,
  RouteEstimate,
} from "../types/api";

export interface ReadinessPatchInput {
  available_icu_beds?: number;
  available_emergency_beds?: number;
  available_ventilators?: number;
  oxygen_available?: boolean;
  available_operation_theatres?: number;
  ct_available?: boolean;
  mri_available?: boolean;
  xray_available?: boolean;
  blood_bank_available?: boolean;
  on_duty_doctors?: number;
  emergency_team_ready?: boolean;
  trauma_team_ready?: boolean;
  specialist_response_time_mins?: number;
  incoming_patients?: number;
  ed_status?: "OPEN" | "LIMITED" | "CLOSED";
  data_source?: "LIVE" | "MANUAL" | "SIMULATED";
  confirmation_status?: "CONFIRMED" | "UNCONFIRMED" | "DIVERTING";
  change_reason?: string;
}

export const hospitalService = {
  listHospitals: (params?: { zone?: string; data_freshness?: string }) => {
    const query = new URLSearchParams();
    if (params?.zone) query.set("zone", params.zone);
    if (params?.data_freshness) query.set("data_freshness", params.data_freshness);
    const qs = query.toString();
    return apiRequest<HospitalListResponse>(`/hospitals${qs ? `?${qs}` : ""}`);
  },
  getHospital: (hospitalId: string) =>
    apiRequest<HospitalSummary>(`/hospitals/${hospitalId}`),
  patchReadiness: (hospitalId: string, payload: ReadinessPatchInput) =>
    apiRequest<HospitalSummary["readiness"]>(`/hospitals/${hospitalId}/readiness`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
};

export interface CreatePatientProfileInput {
  profile_code: string;
  emergency_category: string;
  age_category?: string;
  chief_complaint: string;
  severity?: string;
  consciousness_status?: string;
  breathing_status?: string;
  data_source?: "MANUAL" | "SIMULATED";
}

export const patientService = {
  listProfiles: () =>
    apiRequest<PatientProfileListResponse>("/patients/profiles"),
  createProfile: (payload: CreatePatientProfileInput) =>
    apiRequest<PatientProfile>("/patients/profiles", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};

export const matchingService = {
  assessHospitals: (
    profileId: string,
    etaMinutesByHospital: Record<string, number>
  ) =>
    apiRequest<AssessmentResponse>(`/matching/assess/${profileId}`, {
      method: "POST",
      body: JSON.stringify({ eta_minutes_by_hospital: etaMinutesByHospital }),
    }),
  rankAssessment: (assessmentId: string) =>
    apiRequest<HospitalRankingResponse>(`/matching/rank/${assessmentId}`, {
      method: "POST",
    }),
};

export const routingService = {
  assessHospitals: (originLat: number, originLon: number, includeWeather = true) =>
    apiRequest<BatchRoutingResponse>("/routing/assess-hospitals", {
      method: "POST",
      body: JSON.stringify({
        origin_lat: originLat,
        origin_lon: originLon,
        include_weather: includeWeather,
      }),
    }),
  estimateRoute: (originLat: number, originLon: number, hospitalId: string) =>
    apiRequest<RouteEstimate>("/routing/estimate", {
      method: "POST",
      body: JSON.stringify({
        origin_lat: originLat,
        origin_lon: originLon,
        hospital_id: hospitalId,
        include_weather: true,
      }),
    }),
};

export interface CreatePreAlertInput {
  case_ref?: string;
  patient_profile_id: string;
  hospital_id: string;
  ambulance_ref?: string;
  pickup_lat: number;
  pickup_lon: number;
  priority?: "NORMAL" | "HIGH" | "CRITICAL";
  estimated_arrival_minutes?: number | null;
  route_distance_meters?: number | null;
  eta_provenance?: string;
  suitability_score?: number | null;
  eligibility_status?: string;
  selection_reasons?: string[];
  auto_send?: boolean;
}

export interface HospitalAckResponse {
  id: string;
  pre_alert_id: string;
  hospital_id: string;
  staff_id: string;
  status: string;
  preparation_status: "NOT_STARTED" | "PREPARING" | "READY" | "UNABLE";
  notes: string | null;
  responded_at: string;
}

export const alertService = {
  listPreAlerts: () => apiRequest<PreAlertListResponse>("/alerts/pre-alerts"),
  listIncomingHospitalAlerts: () =>
    apiRequest<PreAlertListResponse>("/alerts/hospital/incoming"),
  acknowledgeAlert: (
    alertId: string,
    preparationStatus: "NOT_STARTED" | "PREPARING" | "READY" | "UNABLE",
    notes?: string
  ) =>
    apiRequest<HospitalAckResponse>(`/alerts/pre-alerts/${alertId}/acknowledge`, {
      method: "POST",
      body: JSON.stringify({ preparation_status: preparationStatus, notes }),
    }),
  unableToAcceptAlert: (
    alertId: string,
    reason: string,
    triggerReassessment = true
  ) =>
    apiRequest<HospitalAckResponse>(
      `/alerts/pre-alerts/${alertId}/unable-to-accept`,
      {
        method: "POST",
        body: JSON.stringify({
          reason,
          trigger_reassessment: triggerReassessment,
        }),
      }
    ),
  updatePreparation: (
    alertId: string,
    preparationStatus: "NOT_STARTED" | "PREPARING" | "READY" | "UNABLE",
    notes?: string
  ) =>
    apiRequest<HospitalAckResponse>(`/alerts/pre-alerts/${alertId}/preparation`, {
      method: "PATCH",
      body: JSON.stringify({ preparation_status: preparationStatus, notes }),
    }),
  createPreAlert: (payload: CreatePreAlertInput) =>
    apiRequest<PreAlert>("/alerts/pre-alerts", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  sendPreAlert: (alertId: string) =>
    apiRequest<PreAlert>(`/alerts/pre-alerts/${alertId}/send`, {
      method: "POST",
    }),
  escalatePreAlert: (alertId: string, reason: string) =>
    apiRequest<EscalationEvent>(`/alerts/pre-alerts/${alertId}/escalate`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),
  listEscalations: (alertId: string) =>
    apiRequest<EscalationEvent[]>(`/alerts/pre-alerts/${alertId}/escalations`),
  processTimeouts: () =>
    apiRequest<{
      timed_out_alerts: number;
      escalations_triggered: number;
      reroutes_initiated: number;
    }>("/alerts/process-timeouts", { method: "POST" }),
};

export const reroutingService = {
  evaluateCase: (
    caseId: string,
    triggerReason: string,
    etaMinutesByHospital?: Record<string, number>
  ) =>
    apiRequest<RerouteEvent>(`/rerouting/evaluate/${caseId}`, {
      method: "POST",
      body: JSON.stringify({
        trigger_reason: triggerReason,
        eta_minutes_by_hospital: etaMinutesByHospital ?? {},
      }),
    }),
  getCaseHistory: (caseId: string) =>
    apiRequest<RerouteEvent[]>(`/rerouting/cases/${caseId}/history`),
  approveEvent: (eventId: string, notes?: string) =>
    apiRequest<RerouteEvent>(`/rerouting/events/${eventId}/approve`, {
      method: "POST",
      body: JSON.stringify({ notes }),
    }),
  rejectEvent: (eventId: string, notes?: string) =>
    apiRequest<RerouteEvent>(`/rerouting/events/${eventId}/reject`, {
      method: "POST",
      body: JSON.stringify({ notes }),
    }),
  manualOverride: (eventId: string, hospitalId: string, reason: string) =>
    apiRequest<RerouteEvent>(`/rerouting/events/${eventId}/manual-override`, {
      method: "POST",
      body: JSON.stringify({ hospital_id: hospitalId, reason }),
    }),
};

export const systemService = {
  getHealth: () => apiRequest<HealthStatus>("/health"),
  runSimulation: () =>
    apiRequest<{ updated_hospitals: number; message: string }>("/simulation/run", {
      method: "POST",
      body: JSON.stringify({}),
    }),
};
