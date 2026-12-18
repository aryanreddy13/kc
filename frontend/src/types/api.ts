export type UserRole = "DISPATCHER" | "HOSPITAL_STAFF" | "AMBULANCE_CREW" | "ADMIN";

export type DataSource = "LIVE" | "MANUAL" | "SIMULATED";
export type DataFreshness = "FRESH" | "AGING" | "STALE";
export type ConfirmationStatus = "CONFIRMED" | "UNCONFIRMED" | "DIVERTING";
export type EDStatus = "OPEN" | "LIMITED" | "CLOSED";

export interface AuthUser {
  subject: string;
  role: UserRole;
  hospitalId?: string | null;
  caseId?: string | null;
  exp: number;
}

export interface HospitalReadiness {
  id: string;
  hospital_id: string;
  available_icu_beds: number;
  available_emergency_beds: number;
  available_ventilators: number;
  oxygen_available: boolean;
  available_operation_theatres: number;
  ct_available: boolean;
  mri_available: boolean;
  xray_available: boolean;
  blood_bank_available: boolean;
  on_duty_doctors: number;
  emergency_team_ready: boolean;
  trauma_team_ready: boolean;
  specialist_response_time_mins: number;
  current_capacity_pct: number;
  incoming_patients: number;
  predicted_capacity_at_arrival_pct: number;
  last_updated_at: string;
  data_source: DataSource;
  data_freshness: DataFreshness;
  confirmation_status: ConfirmationStatus;
}

export interface HospitalSummary {
  id: string;
  hospital_code: string;
  name: string;
  address: string;
  zone: string;
  latitude: number;
  longitude: number;
  ownership_type: "GOVERNMENT" | "PRIVATE";
  ed_status: EDStatus;
  has_cardiology: boolean;
  has_neurology: boolean;
  has_stroke_care: boolean;
  has_trauma_care: boolean;
  total_icu_beds: number;
  total_emergency_beds: number;
  total_ventilators: number;
  total_operation_theatres: number;
  has_oxygen_supply: boolean;
  has_ct_scan: boolean;
  has_mri: boolean;
  has_blood_bank: boolean;
  specialist_departments: string[];
  is_simulated: boolean;
  simulation_disclaimer: string;
  readiness: HospitalReadiness | null;
}

export interface HospitalListResponse {
  total: number;
  items: HospitalSummary[];
}

export interface PatientProfile {
  id: string;
  profile_code: string;
  emergency_category: string;
  age_years: number | null;
  age_category: string;
  chief_complaint: string;
  severity: string;
  verification_status: string;
  validation_warnings: string[];
  data_source: DataSource;
  is_simulated: boolean;
  created_at: string;
}

export interface PatientProfileListResponse {
  total: number;
  items: PatientProfile[];
}

export interface PreAlert {
  id: string;
  case_id: string;
  hospital_id: string;
  status: "PENDING" | "ACKNOWLEDGED" | "UNABLE_TO_ACCEPT" | "DIVERTED" | "TIMED_OUT" | "CANCELLED";
  priority: "NORMAL" | "HIGH" | "CRITICAL";
  preparation_status: "NOT_STARTED" | "PREPARING" | "READY" | "UNABLE";
  notification_mode: "RESEND_LIVE" | "SIMULATED";
  delivery_status: "PENDING" | "SENT" | "SIMULATED" | "FAILED";
  external_message_id: string | null;
  payload_snapshot: Record<string, unknown>;
  sent_at: string | null;
  acknowledged_at: string | null;
  expires_at: string;
  created_at: string;
}

export interface PreAlertListResponse {
  total: number;
  items: PreAlert[];
}

export interface RouteEstimate {
  id: string;
  hospital_id: string | null;
  origin_lat: number;
  origin_lon: number;
  dest_lat: number;
  dest_lon: number;
  distance_meters: number;
  baseline_eta_minutes: number;
  weather_penalty_minutes: number;
  adjusted_eta_minutes: number;
  routing_source: "OSRM_LIVE" | "FALLBACK_HAVERSINE";
  is_routing_fallback: boolean;
  weather_source: string;
  weather_risk_level: string;
  flood_corridors_crossed: string[];
  route_geojson: { type: string; coordinates: number[][] } | null;
  warnings: string[];
  traffic_awareness_note: string;
  flood_heuristic_note: string;
}

export interface HealthStatus {
  status: string;
  stage: string;
}

export interface BatchRoutingResponse {
  origin_lat: number;
  origin_lon: number;
  weather_source: string;
  weather_risk_level: string;
  eta_minutes_by_hospital: Record<string, number>;
  routes: RouteEstimate[];
}

export interface FactorScoreItem {
  factor_name: string;
  score: number | null;
  weight_pct: number;
  weighted_contribution: number | null;
  is_complete: boolean;
  reason: string;
}

export interface AssessmentResponse {
  id: string;
  patient_profile_id: string;
  emergency_category: string;
  eligible_count: number;
  ineligible_count: number;
  unverified_count: number;
  complete_scores_count: number;
  incomplete_scores_count: number;
  disclaimer: string;
  created_at: string;
}

export interface HospitalExplanationDetail {
  hospital_id: string;
  hospital_code: string;
  hospital_name: string;
  is_simulated: boolean;
  rank: number | null;
  group: string;
  eligibility_status: "ELIGIBLE" | "INELIGIBLE" | "UNVERIFIED";
  overall_score: number | null;
  eta_minutes: number | null;
  matched_mandatory_requirements: string[];
  unavailable_or_unverified_mandatory: string[];
  recommended_capabilities_available: string[];
  recommended_capabilities_missing: string[];
  data_source: string | null;
  data_freshness: string | null;
  confirmation_status: string | null;
  readiness_timestamp: string | null;
  incomplete_reasons: string[];
  explanation_text: string;
}

export interface RankedHospitalEntry {
  rank: number | null;
  hospital_id: string;
  hospital_code: string;
  hospital_name: string;
  is_simulated: boolean;
  eligibility_status: "ELIGIBLE" | "INELIGIBLE" | "UNVERIFIED";
  overall_score: number | null;
  is_complete: boolean;
  eta_minutes: number | null;
  data_source: string | null;
  data_freshness: string | null;
  confirmation_status: string | null;
  readiness_timestamp: string | null;
  factor_scores: FactorScoreItem[];
  incomplete_reasons: string[];
  explanation: HospitalExplanationDetail;
}

export interface RecommendationSummary {
  best_hospital_id: string | null;
  best_hospital_code: string | null;
  best_hospital_name: string | null;
  best_hospital_score: number | null;
  best_hospital_eta_minutes: number | null;
  eligible_complete_count: number;
  eligible_incomplete_count: number;
  unverified_count: number;
  ineligible_count: number;
  warnings: string[];
  human_review_required: boolean;
  human_review_reasons: string[];
  recommendation_message: string;
}

export interface HospitalRankingResponse {
  id: string;
  assessment_id: string;
  patient_profile_id: string;
  ranking_version: string;
  ordered_hospital_ids: string[];
  recommended_hospital_id: string | null;
  summary: RecommendationSummary;
  ranked_eligible_complete: RankedHospitalEntry[];
  eligible_incomplete: RankedHospitalEntry[];
  unverified_hospitals: RankedHospitalEntry[];
  ineligible_hospitals: RankedHospitalEntry[];
  warnings: string[];
  disclaimer: string;
  created_at: string;
}

export interface EscalationEvent {
  id: string;
  pre_alert_id: string;
  escalation_provider: string;
  escalation_status: "TRIGGERED" | "SIMULATED" | "FAILED" | "RESOLVED";
  external_event_id: string | null;
  reason: string;
  triggered_at: string;
}

export interface RerouteEvent {
  id: string;
  case_id: string;
  previous_hospital_id: string;
  proposed_hospital_id: string | null;
  approved_hospital_id: string | null;
  assessment_id: string | null;
  ranking_id: string | null;
  trigger_reason: string;
  explanation: string;
  previous_eta: number | null;
  proposed_eta: number | null;
  approval_status:
    | "PENDING_APPROVAL"
    | "APPROVED"
    | "REJECTED"
    | "MANUAL_OVERRIDE"
    | "NO_ALTERNATIVE";
  approved_by: string | null;
  override_reason: string | null;
  created_at: string;
  approved_at: string | null;
}
