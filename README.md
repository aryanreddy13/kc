# Golden-Hour Ambulance Routing & Hospital Pre-Alert — Mumbai Edition

## Stage 2: Hospital Database & Readiness Management

This repository implements **Stage 2** of the approved architecture: the PostgreSQL-backed Hospital Database, Readiness Management, Data Freshness tracking (`FRESH`, `AGING`, `STALE`), Readiness Simulator, and FastAPI CRUD/Search endpoints.

> **Simulation Notice:** All 18 hospitals in the Mumbai seed dataset are **fictional** and explicitly labeled `SIMULATED` (`is_simulated = true`). No real hospital names are paired with fabricated availability data.

---

## Setup Instructions

### 1. Start PostgreSQL (Docker Compose)
```powershell
copy .env.example .env
docker compose up -d postgres
```

### 2. Create Virtual Environment & Install Dependencies
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r backend\requirements.txt
```

### 3. Run Alembic Migrations
```powershell
cd backend
alembic upgrade head
```

### 4. Seed Fictional Mumbai Hospitals (18 hospitals across 6 zones)
```powershell
cd backend
python -m app.seeds.seed
```

### 5. Run the FastAPI Server
```powershell
cd backend
uvicorn app.main:app --reload
```
Interactive OpenAPI documentation is available at `http://127.0.0.1:8000/docs`.

### 6. Run Automated Tests
```powershell
cd backend
pytest -v
```

---

## Stage 2 API Endpoints (`/api/v1`)

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/v1/health` | Service health check |
| `GET` | `/api/v1/hospitals` | List hospitals with optional `zone`, `ownership_type`, `ed_status`, `data_source`, `data_freshness` filters |
| `POST` | `/api/v1/hospitals` | Create a hospital with initial readiness |
| `GET` | `/api/v1/hospitals/search` | Search by text (`q`), zone, clinical capabilities, min ICU/ED beds, imaging, blood group, freshness |
| `GET` | `/api/v1/hospitals/{hospital_id}` | Get static hospital profile + current dynamic readiness |
| `GET` | `/api/v1/hospitals/{hospital_id}/readiness` | Get current dynamic readiness |
| `PATCH` | `/api/v1/hospitals/{hospital_id}/readiness` | Update readiness (validates against static totals) and append `hospital_readiness_logs` |
| `GET` | `/api/v1/hospitals/{hospital_id}/history` | Retrieve historical readiness snapshots |
| `POST` | `/api/v1/simulation/run` | Simulate fluctuations across Mumbai hospitals (with optional `seed` and `simulate_stale_count`) |
| `POST` | `/api/v1/simulation/reset` | Reset fictional hospitals to baseline readiness |

---

## Stage 3: Patient Emergency Profiling

> **Clinical Validation Disclaimer:** The category-to-capability mappings in `app/services/clinical_mapping.py` are **configurable prototype rules for software demonstration only**, NOT validated medical guidance. Qualified clinical experts must review and validate all mappings before any real-world deployment.
>
> **Simulated Data Disclaimer:** All 10 seeded demo patient profiles (`PAT-SIM-001` through `PAT-SIM-010`) use synthetic data and are explicitly labeled `is_simulated = true` and `data_source = SIMULATED`.

### Supported Emergency Categories
1. `CARDIAC_EMERGENCY`
2. `STROKE`
3. `MAJOR_TRAUMA`
4. `ROAD_TRAFFIC_ACCIDENT`
5. `RESPIRATORY_EMERGENCY`
6. `OBSTETRIC_EMERGENCY`
7. `PEDIATRIC_EMERGENCY`
8. `BURNS`
9. `SEVERE_INFECTION_SEPSIS`
10. `GENERAL_MEDICAL_EMERGENCY`

### Clinical Mapping & Patient-Specific Overrides
- Each category defines **mandatory** vs **recommended** tiers across `departments`, `specialists`, `equipment`, `infrastructure`, and `diagnostics`.
- Profiles support `patient_overrides` (`add_departments`, `remove_departments`, `add_specialists`, `remove_specialists`, `add_equipment_infrastructure`, `remove_equipment_infrastructure`) and `requires_blood_bank` overrides so individual patients are never forced into identical assumptions.

### Data Completeness & Uncertainty Rules
- Supported verification statuses: `CONFIRMED`, `UNCONFIRMED`, `UNKNOWN`.
- Missing fields (e.g., unknown allergies, medical history, blood group, severity, consciousness, breathing, pregnancy status) remain `UNKNOWN` and are never silently converted to `CONFIRMED`.
- Incompatible combinations (e.g., `PEDIATRIC_EMERGENCY` with adult age, `OBSTETRIC_EMERGENCY` with `NOT_APPLICABLE` pregnancy status, `CONFIRMED` profile with all-`UNKNOWN` core observations) are rejected with HTTP `422`.

### Stage 3 API Endpoints (`/api/v1/patients`)

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/patients/profiles` | Create a structured patient emergency profile |
| `GET` | `/api/v1/patients/profiles` | List profiles (filter by `emergency_category`, `severity`, `verification_status`, `is_simulated`) |
| `GET` | `/api/v1/patients/profiles/{profile_id}` | Retrieve a patient emergency profile by ID |
| `PATCH` | `/api/v1/patients/profiles/{profile_id}` | Update a profile and recompute effective requirements |
| `GET` | `/api/v1/patients/emergency-categories` | List all supported emergency categories |
| `GET` | `/api/v1/patients/emergency-categories/{category}/requirements` | Get prototype mandatory & recommended requirements for a category |

#### Example Create Request (`POST /api/v1/patients/profiles`)
```json
{
  "profile_code": "PAT-DEMO-101",
  "emergency_category": "STROKE",
  "age_years": 64,
  "age_category": "ADULT",
  "chief_complaint": "Sudden slurred speech and right-arm weakness",
  "symptoms": ["dysarthria", "hemiparesis"],
  "severity": "CRITICAL",
  "consciousness_status": "ALERT",
  "breathing_status": "NORMAL",
  "pregnancy_status": "NOT_APPLICABLE",
  "patient_overrides": {
    "add_specialists": ["Interventional Neuroradiologist"]
  },
  "data_source": "MANUAL",
  "verification_status": "UNCONFIRMED"
}
```

---

## Stage 4: Function-Centric Adaptive Weighting (FCAW) Engine

> **Clinical Validation Disclaimer:** FCAW is an **experimental prototype decision-support mechanism** and is **NOT clinically validated**. Scores do not represent survival probability, treatment success, or medical recommendations.

### Two-Step Process
1. **Hard Clinical Eligibility Filter (`app/services/fcaw/eligibility.py`):**
   - Evaluates all mandatory patient requirements (`departments`, `specialists`, `equipment`, `infrastructure`, `diagnostics`, and `blood_bank` where applicable).
   - Outcomes: `ELIGIBLE` (all mandatory confirmed available), `INELIGIBLE` (at least one confirmed unavailable — never scored), `UNVERIFIED` (missing, `UNKNOWN`, `UNCONFIRMED`, or `STALE` readiness).
2. **FCAW Weighted Scoring (`app/services/fcaw/scoring.py`):**
   - Runs **only** on `ELIGIBLE` hospitals.
   - Prototype default weights (must be non-negative and sum to `100%`):
     - `clinical_capability_fit`: **30%**
     - `infrastructure_availability`: **20%** (scores **only** patient-relevant tracked infrastructure from Stage 3's resolver; irrelevant beds/equipment do not affect score; mandatory items weighted `2x`, recommended `1x`)
     - `travel_eta_suitability`: **20%** (requires ETA input; marks assessment incomplete if missing)
     - `staff_and_readiness`: **15%**
     - `predicted_capacity_at_arrival`: **10%** (`predicted_capacity_at_arrival_pct` represents **predicted occupancy %** at arrival where `0%` = empty and `100%` = full; scored inversely as `clamp(100 - occ, 0, 100)`; marks incomplete if missing or `STALE`)
     - `data_reliability`: **5%** (uses configurable prototype demonstration assumptions distinguishing `LIVE`, `MANUAL`, and `SIMULATED` sources plus freshness & confirmation status — **not** measured or clinically validated reliability)

### Stage 4 API Endpoints (`/api/v1/matching`)

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/matching/assess/{profile_id}` | Run eligibility filter + FCAW scoring and persist audit assessment |
| `GET` | `/api/v1/matching/assessments/{assessment_id}` | Retrieve a persisted assessment |
| `GET` | `/api/v1/matching/weights/{emergency_category}` | Get configured FCAW weight profile for an emergency category |
| `GET` | `/api/v1/matching/eligibility/{profile_id}` | Run Step 1 hard eligibility filter only |

---

## Stage 5: Explainable Hospital Ranking & Recommendation

> **Decision-Support Disclaimer:** Hospital rankings are a **prototype decision-support output**, NOT a clinical recommendation or guarantee of treatment outcome. Human dispatcher review is always required.

### Ranking & Grouping Rules (`stage5-fcaw-rank-v1.0.0`)
1. **`ELIGIBLE_COMPLETE`** (numerically ranked `1..N`): Sorted by `overall_score DESC`, then `eta_minutes ASC` (if supplied in `assessment.eta_inputs`), then `data_freshness` (`FRESH > AGING > STALE`), then `confirmation_status` (`CONFIRMED > UNCONFIRMED > DIVERTING`), then `hospital_code ASC`.
2. **`ELIGIBLE_INCOMPLETE`** (unranked): Displayed separately without a numeric rank; null scores are never treated as zero.
3. **`UNVERIFIED`** (unranked): Displayed separately with explicit reasons; never recommended.
4. **`INELIGIBLE`** (unranked): Displayed separately with failed mandatory requirements; never recommended.

### Stage 5 API Endpoints (`/api/v1/matching`)

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/matching/rank/{assessment_id}` | Generate and persist an immutable explainable ranking from an assessment |
| `GET` | `/api/v1/matching/rankings/{ranking_id}` | Retrieve a persisted ranking by ID |
| `GET` | `/api/v1/matching/rankings/{ranking_id}/explanations` | Retrieve structured human-readable explanations for all hospitals in a ranking |

---

## Stage 6: OSRM Routing & Weather/Flood Awareness

- **OSRM Routing (`app/services/routing_service.py`):** Fetches driving distance, baseline duration, and GeoJSON geometry from `OSRM_BASE_URL`, with automatic `FALLBACK_HAVERSINE` (1.35x road factor at `FALLBACK_AVERAGE_SPEED_KMH`) and explicit warning when OSRM is unreachable.
- **Weather & Flood Awareness (`app/services/weather_service.py`):** Queries Open-Meteo for current precipitation/rain/wind and applies prototype Mumbai flood-corridor ETA penalties (`LOW` 0%, `MODERATE` +10%, `HIGH` +25%, `SEVERE` +45%). Falls back cleanly to `FALLBACK_UNAVAILABLE` without fabricating weather data.

### Stage 6 API Endpoints (`/api/v1/routing`)

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/routing/estimate` | Compute OSRM + weather-adjusted ETA to a hospital or coordinates |
| `POST` | `/api/v1/routing/assess-hospitals` | Batch-compute `eta_minutes_by_hospital` for direct input into `/api/v1/matching/assess/{profile_id}` |
| `GET` | `/api/v1/routing/assessments/{assessment_id}` | Retrieve a persisted routing assessment |
| `GET` | `/api/v1/routing/weather` | Get Open-Meteo weather and prototype flood-risk status for coordinates |

---

## Stage 7: Hospital Pre-Alert, Acknowledgement & Dynamic Rerouting

- **Pre-Alerts & Resend (`app/services/alert_service.py`, `notification_service.py`):** Generates PII-free structured pre-alerts persisted in `pre_alerts`. Uses Resend when `RESEND_API_KEY` is configured, or `SIMULATED` mode otherwise.
- **Hospital Acknowledgement & Timeouts (`app/services/background_worker.py`, `escalation_service.py`):** Hospital staff (scoped to their assigned `hospital_id`) can acknowledge, report `UNABLE_TO_ACCEPT`, or update preparation status. Expired `PENDING` alerts are marked `TIMED_OUT`, escalated via PagerDuty Events API v2 (or `SIMULATED`), and trigger reassessment without auto-redirecting the ambulance.
- **Dynamic Rerouting (`app/services/rerouting_service.py`):** Re-runs Stage 4 FCAW and Stage 5 Ranking + routing/weather ETAs, generates explainable reroute proposals, and requires dispatcher approval (`approve`, `reject`, or `manual-override`) before diverting the previous hospital and pre-alerting the new destination.

### Stage 7 API Endpoints (`/api/v1`)

| Method | Endpoint | Description |
|---|---|---|
| `POST` / `GET` | `/api/v1/alerts/pre-alerts` | Create / list structured pre-alerts |
| `GET` | `/api/v1/alerts/pre-alerts/{id}` | Retrieve a pre-alert |
| `POST` | `/api/v1/alerts/pre-alerts/{id}/send` | Dispatch Resend or `SIMULATED` email (duplicate-protected) |
| `POST` | `/api/v1/alerts/pre-alerts/{id}/cancel` | Cancel an active pre-alert |
| `GET` | `/api/v1/alerts/hospital/incoming` | List incoming alerts scoped to authenticated hospital staff |
| `POST` | `/api/v1/alerts/pre-alerts/{id}/acknowledge` | Acknowledge incoming case & set preparation status |
| `POST` | `/api/v1/alerts/pre-alerts/{id}/unable-to-accept` | Report inability to accept (optionally triggers reassessment) |
| `PATCH` | `/api/v1/alerts/pre-alerts/{id}/preparation` | Update hospital preparation status |
| `POST` / `GET` | `/api/v1/alerts/pre-alerts/{id}/escalate(s)` | Trigger or list PagerDuty / `SIMULATED` escalations |
| `POST` | `/api/v1/alerts/process-timeouts` | Run idempotent timeout/escalation/reroute polling tick |
| `POST` | `/api/v1/rerouting/evaluate/{case_id}` | Evaluate dynamic rerouting using FCAW & Ranking |
| `GET` | `/api/v1/rerouting/cases/{case_id}/history` | Retrieve complete rerouting history for a case |
| `POST` | `/api/v1/rerouting/events/{id}/approve` | Approve reroute (diverts old hospital, pre-alerts new) |
| `POST` | `/api/v1/rerouting/events/{id}/reject` | Reject reroute and keep current destination |
| `POST` | `/api/v1/rerouting/events/{id}/manual-override` | Manually override destination with recorded reason |





