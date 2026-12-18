# COMPREHENSIVE PROJECT AUDIT REPORT
## Golden-Hour Ambulance Routing & Hospital Pre-Alert — Mumbai Edition (Stages 1–6)

**Audit Date:** 2026-12-18  
**Scope:** Read-only technical audit of Stages 1–6 (no existing source files were modified; Stages 7 and 8 were not started).

---

## 1. Executive Summary

The backend codebase (`c:\Projects\kc\backend`) implements a modular FastAPI + SQLAlchemy 2.0 + Alembic + Pydantic v2 architecture covering **Stage 2 (Hospital Database & Readiness)**, **Stage 3 (Patient Emergency Profiling)**, **Stage 4 (FCAW Suitability Engine)**, **Stage 5 (Explainable Hospital Ranking)**, and **Stage 6 (OSRM Routing & Open-Meteo Weather/Flood Awareness)**.

All **40 automated tests** pass (`pytest -v`, 2.52s) and all **8 end-to-end audit scenarios** pass when executed against an in-memory SQLite database with mocked OSRM/Open-Meteo HTTP transports. However, **live PostgreSQL integration testing could not be performed** on this host (neither PostgreSQL nor Docker is installed/running), **authentication/RBAC and CORS are not yet implemented**, and **clinical/flood heuristics are prototype defaults** awaiting domain-expert validation.

---

## 2. Stage-Wise Verification

| Stage | Module | Status | Rationale |
|---|---|---|---|
| **Stage 1** | Project Architecture | **VERIFIED** | Modular domain layout (`core`, `models`, `schemas`, `services`, `services/fcaw`, `api/v1`, `seeds`), city-independent matching core, Mumbai-specific data/corridors isolated to `seeds/` and `weather_service.py`. |
| **Stage 2** | Hospital Database & Readiness | **PARTIALLY VERIFIED** | Models, validation, freshness (`FRESH`/`AGING`/`STALE`), simulator, history logs, and 18 `SIMULATED` hospitals verified in SQLite; **live PostgreSQL CRUD/migration execution not performed** due to missing local Postgres/Docker. |
| **Stage 3** | Patient Emergency Profiling | **VERIFIED** | All 10 categories, mandatory vs recommended tiers, patient overrides, non-blocking intake warnings (`validation_warnings`), `UNKNOWN`/`UNCONFIRMED` preservation, and 10 `SIMULATED` demo profiles verified. Clinical rules remain prototype defaults. |
| **Stage 4** | FCAW Suitability Engine | **VERIFIED** | Two-step hard eligibility filter + 6-factor weighted scoring verified. `INELIGIBLE`/`UNVERIFIED` hospitals never scored; missing ETA/capacity produces incomplete assessments (`overall_score=null`); patient-specific infrastructure and occupancy semantics verified. |
| **Stage 5** | Explainable Hospital Ranking | **VERIFIED** | 4-group separation (`ELIGIBLE_COMPLETE`, `ELIGIBLE_INCOMPLETE`, `UNVERIFIED`, `INELIGIBLE`), score/ETA/freshness/confirmation tie-breakers, data-driven explanations, and immutable `hospital_rankings` persistence verified. |
| **Stage 6** | OSRM Routing & Weather/Flood | **PARTIALLY VERIFIED** | OSRM + Open-Meteo HTTP clients, `FALLBACK_HAVERSINE`, `FALLBACK_UNAVAILABLE`, flood-corridor heuristics, and `routing_assessments` persistence verified via `MockTransport`; **no live OSRM/Open-Meteo network test or `GET /routing/assessments/{id}` retrieval endpoint**. |

---

## 3. Feature Traceability Matrix

| Feature | Source File | Function / API | Test | Result |
|---|---|---|---|---|
| Hospital & Readiness Models | `backend/app/models/hospital.py` | `Hospital`, `HospitalReadiness`, `HospitalReadinessLog` | `test_models.py::test_postgresql_ddl_compilation` | PASS |
| 18 Fictional Mumbai Hospitals | `backend/app/seeds/mumbai_hospitals.py` | `get_fictional_mumbai_hospitals`, `seed_mumbai_hospitals` | `test_models.py::test_seed_creates_18_hospitals_across_all_6_zones` | PASS |
| Data Freshness (`FRESH`/`AGING`/`STALE`) | `backend/app/services/freshness.py` | `compute_data_freshness` | `test_freshness.py::test_freshness_thresholds` | PASS |
| Stale Never Confirmed Guard | `backend/app/services/hospital_service.py` | `refresh_readiness_freshness` | `test_freshness.py::test_stale_readiness_is_never_treated_as_confirmed` | PASS |
| Hospital CRUD, Search & History | `backend/app/api/v1/hospitals.py` | `GET/POST /hospitals`, `GET /search`, `PATCH /{id}/readiness`, `GET /{id}/history` | `test_api_hospitals.py` (4 tests) | PASS |
| Readiness Simulator & Reset | `backend/app/services/simulator.py`, `api/v1/simulation.py` | `POST /simulation/run`, `POST /simulation/reset` | `test_simulation.py` (2 tests) | PASS |
| Patient Profile Model & 10 Categories | `backend/app/models/patient.py`, `patient_enums.py` | `PatientEmergencyProfile`, `EmergencyCategory` | `test_patient_profiling.py::test_all_10_emergency_categories_have_mappings` | PASS |
| Clinical Mapping & Overrides | `backend/app/services/clinical_mapping.py` | `resolve_patient_requirements` | `test_patient_profiling.py::test_mandatory_vs_recommended_and_patient_overrides` | PASS |
| Non-Blocking Intake & Warnings | `backend/app/schemas/patient.py` | `evaluate_clinical_warnings_and_downgrades` | `test_patient_profiling.py::test_invalid_age_rejected_and_incomplete_intake_warns_not_blocks` | PASS |
| Patient Profiling Endpoints | `backend/app/api/v1/patients.py` | `POST/GET/PATCH /patients/profiles`, `GET /emergency-categories*` | `test_patient_profiling.py::test_patient_profile_api_crud_and_category_endpoints` | PASS |
| Hard Clinical Eligibility Filter | `backend/app/services/fcaw/eligibility.py` | `evaluate_hospital_eligibility`, `GET /matching/eligibility/{id}` | `test_fcaw.py::test_eligibility_outcomes_available_unavailable_unknown_and_stale` | PASS |
| FCAW 6-Factor Scoring & Weights | `backend/app/services/fcaw/scoring.py`, `weights.py` | `assess_hospital_for_patient`, `FCAWWeights` | `test_fcaw.py` (5 tests) | PASS |
| Assessment Persistence & API | `backend/app/services/fcaw/assessment_service.py`, `api/v1/matching.py` | `POST /matching/assess/{id}`, `GET /matching/assessments/{id}` | `test_fcaw.py::test_matching_api_endpoints_and_persistence` | PASS |
| Explainable Ranking & Persistence | `backend/app/services/fcaw/ranking.py`, `api/v1/matching.py` | `POST /matching/rank/{id}`, `GET /rankings/{id}(/explanations)` | `test_ranking.py` (4 tests) | PASS |
| OSRM Routing & Fallback | `backend/app/services/routing_service.py`, `api/v1/routing.py` | `get_osrm_route`, `POST /routing/estimate`, `POST /routing/assess-hospitals` | `test_routing_weather.py::test_osrm_live_and_fallback_behavior` | PASS |
| Open-Meteo & Flood Corridors | `backend/app/services/weather_service.py`, `api/v1/routing.py` | `fetch_weather_for_location`, `detect_flood_corridors`, `GET /routing/weather` | `test_routing_weather.py::test_open_meteo_weather_and_flood_corridor_penalties` | PASS |

---

## 4. Test Execution Report

| Command | Outcome | Details |
|---|---|---|
| `..\.venv\Scripts\pytest.exe -v` | **40 passed, 0 failed** (2.52s) | Executed on Python 3.11.9 against in-memory SQLite (`StaticPool`) and `httpx.MockTransport` for OSRM/Open-Meteo. 2 deprecation warnings (`starlette.testclient` httpx warning, `HTTP_422_UNPROCESSABLE_ENTITY`). |
| `..\.venv\Scripts\alembic.exe heads` | `0006_stage6_routing (head)` | Single clean head. |
| `..\.venv\Scripts\alembic.exe history` | Valid linear chain | `0001_stage2_hospitals` → `0002_stage3_patient_profiles` → `0003_patient_validation_warnings` → `0004_stage4_assessments` → `0005_stage5_rankings` → `0006_stage6_routing (head)`. |
| Live PostgreSQL `alembic upgrade head` | **NOT EXECUTED** | `psql` and `docker` are not installed/available on this host. |

---

## 5. Critical Bugs

**None identified in core eligibility/scoring/ranking safety logic** (no `INELIGIBLE` or `UNVERIFIED` hospital can be scored or recommended, `STALE` readiness cannot remain `CONFIRMED`, and missing ETA/capacity cannot produce a numeric score).

---

## 6. Major Issues

1. **No Live PostgreSQL Integration Test:** Migrations (`0001`–`0006`) and JSON/UUID/CheckConstraint behavior have only been verified via SQLite runtime tests and SQLAlchemy `postgresql` dialect DDL compilation (`CreateTable`), not against a live PostgreSQL server.
2. **No Authentication, RBAC, or CORS:** All `/api/v1/*` endpoints are currently unauthenticated, and `CORSMiddleware` is not configured in `backend/app/main.py`.
3. **Missing Routing Assessment Retrieval Endpoint:** `routing_assessments` rows are persisted in PostgreSQL, but there is no `GET /api/v1/routing/assessments/{id}` or history endpoint to retrieve persisted routes.
4. **OSRM Traffic & Retry Limitations:** OSRM `router.project-osrm.org` provides static road-network duration, **not** live traffic-aware travel times, and `get_osrm_route` performs a single HTTP attempt without retries or circuit-breaker state.
5. **Open-Meteo Rainfall Heuristic vs. Confirmed Road Closures:** `weather_service.py` applies rainfall + proximity corridor penalties (`+10%` / `+25%` / `+45%`), which are prototype heuristics — not verified BMC/IMD road-closure or waterlogging sensor feeds.
6. **Baseline ED Equipment Assumption (`_BASELINE_ED_ITEMS`):** In `eligibility.py`, bedside devices (`ECG`, `Cardiac Monitor`, `Defibrillator`, `Pulse Oximeter`, etc.) are assumed available when `has_general_emergency=True` and `ed_status != CLOSED`, because Stage 2 does not track them as separate columns.

---

## 7. Minor Issues

1. **In-Memory Pagination on `list_hospitals` & No Pagination on `search_hospitals`:** `hospital_service.list_hospitals` loads all matching rows before slicing `[offset : offset + limit]`, and `search_hospitals` has no `limit`/`offset` parameters.
2. **No Weather Caching:** `fetch_weather_for_location` does not cache responses across nearby requests (though `assess-hospitals` shares one weather call per batch).
3. **Starlette 422 Constant Deprecation Warning:** `backend/app/api/v1/hospitals.py` uses `HTTP_422_UNPROCESSABLE_ENTITY` (2 warnings in pytest).
4. **Frontend Not Yet Present:** Expected, as Stage 8 has not started.

---

## 8. Data Provenance Report

| Category | Where Used | Labeling & Safeguards |
|---|---|---|
| **REAL** | None (no live hospital/telemetry feeds connected) | — |
| **SIMULATED** | 18 Mumbai hospitals (`mumbai_hospitals.py`), 10 patient profiles (`patient_profiles.py`), `simulator.py` | Explicitly flagged `is_simulated=True`, `data_source="SIMULATED"`, `(Simulated)` name suffix, and `simulation_disclaimer`. |
| **MANUAL** | `PATCH /hospitals/{id}/readiness` (default), `POST /patients/profiles` (default) | Stored as `data_source="MANUAL"`; freshness decays to `AGING`/`STALE` over time. |
| **FALLBACK** | `routing_service.py` (`FALLBACK_HAVERSINE`), `weather_service.py` (`FALLBACK_UNAVAILABLE`) | Explicitly flagged `is_routing_fallback=True` and surfaced in `warnings`; never labeled as live road/weather data. |
| **UNAVAILABLE** | Missing hospital capabilities, `STALE`/`UNCONFIRMED` readiness, missing ETA/capacity | Eligibility marks `UNAVAILABLE`/`UNVERIFIED`; scoring marks `is_complete=False`, `overall_score=None`. |

---

## 9. Security and Privacy Report

- **PII Minimization:** `PatientEmergencyProfile` stores pseudonymous `profile_code`, age/category, clinical observations, and notes; **no Aadhaar, full name, phone, or home address** is stored.
- **Secrets:** No hardcoded API keys; DB/external URLs load from `.env` via `pydantic-settings`.
- **Gaps (DPDP Act 2023 Readiness):** No legal assessment has been performed. Before production, RBAC/JWT authentication, TLS, CORS allowlisting, encryption-at-rest verification, and consent/retention policies are required.
- **Safety Guardrails:** Incomplete emergency intake emits `validation_warnings` without blocking dispatch; `human_review_required=True` is enforced on all rankings.

---

## 10. End-to-End Scenario Results (Executed)

| Scenario | Description | Observed Result |
|---|---|---|
| **SCEN1** | Eastern Suburbs cardiac emergency; nearest hospital lacks cardiac capability | **PASS** — `SCEN1-NEAR` marked `INELIGIBLE`, never recommended. |
| **SCEN2** | Stroke patient requiring CT + Stroke Care | **PASS** — Hospitals lacking mandatory stroke/CT marked `INELIGIBLE`; only `ELIGIBLE` ranked. |
| **SCEN3** | Hospital with high capacity but `STALE` readiness | **PASS** — Placed in `UNVERIFIED`, never recommended. |
| **SCEN4** | Top-ranked hospital loses ICU beds (`available_icu_beds=0`) | **PASS** — Subsequent assessment lowers its score / updates ranking. |
| **SCEN5** | OSRM unreachable | **PASS** — Returns `FALLBACK_HAVERSINE` with `is_fallback=True` and warning. |
| **SCEN6** | Open-Meteo unreachable | **PASS** — Returns `FALLBACK_UNAVAILABLE`, `rain_mm=None`, `penalty_multiplier=0.0`. |
| **SCEN7** | Manual-only hospital (no live feed) | **PASS** — Reports `data_source="MANUAL"`, `data_freshness="FRESH"`. |
| **SCEN8** | All hospitals unverified / incomplete | **PASS** — `recommended_hospital_id=None`, `human_review_required=True`, explicit no-recommendation message. |

---

## 11. Missing Functionality (Expected Future Stages)

- **Stage 7:** Hospital Pre-Alert (Resend email), Hospital Acknowledgement workflow, PagerDuty escalation, Dynamic Emergency Rerouting.
- **Stage 8:** React + Vite + OpenStreetMap Dispatcher & Ambulance Dashboards.
- **Cross-Cutting:** Authentication/RBAC, CORS middleware, live PostgreSQL CI job, `GET /routing/assessments/{id}` retrieval endpoint.

---

## 12. Final Readiness Assessment

| Component | Readiness (Prototype) | Notes |
|---|---|---|
| **Backend Architecture** | **Ready (Prototype)** | Clean modular FastAPI + SQLAlchemy 2.0 separation. |
| **Database** | **Conditional** | Migrations `0001`–`0006` clean; requires live PostgreSQL verification. |
| **Hospital Readiness** | **Ready (Prototype)** | Strong validation, freshness, history logs, and simulation labeling. |
| **Patient Profiling** | **Ready (Prototype)** | Non-blocking intake + warnings; awaits clinician mapping review. |
| **FCAW Engine** | **Ready (Prototype)** | Sound two-step gating & incomplete handling; awaits weight review. |
| **Hospital Ranking** | **Ready (Prototype)** | Deterministic tie-breakers, explanations, and audit persistence. |
| **Routing & Weather** | **Conditional** | Clean OSRM/Open-Meteo fallbacks; lacks live traffic, retries, and route retrieval endpoint. |
| **Privacy & Security** | **Not Production-Ready** | PII-minimized, but lacks auth/RBAC and CORS. |
| **Overall Prototype** | **Solid Backend Core (Stages 1–6)** | Ready for Stage 7/8 after addressing P0/P1 items below. |

---

## 13. Recommended Next Steps

- **P0 (Critical):** Run `alembic upgrade head`, `seed.py`, and full `pytest` suite against a **live PostgreSQL instance**; obtain **clinician review** of `clinical_mapping.py` and `weights.py` before any real-world pilot.
- **P1 (Major):** Implement **Authentication/RBAC** and **CORS**; add `GET /api/v1/routing/assessments/{id}` for route audit retrieval; add OSRM retry/circuit-breaker and explicit traffic-unawareness disclaimer in UI.
- **P2 (Important):** Add DB-level pagination to `list_hospitals` and `search_hospitals`; add short-TTL caching for Open-Meteo weather queries.
- **P3 (Optional):** Replace `HTTP_422_UNPROCESSABLE_ENTITY` with `HTTP_422_UNPROCESSABLE_CONTENT` to clear Starlette deprecation warnings.
