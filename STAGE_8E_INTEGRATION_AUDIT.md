# Stage 8E — End-to-End Integration & Reliability Audit Report

**Date:** 2026-12-18  
**Scope:** Full-stack integration, security, data integrity, and reliability audit of **Singularity 2.0 (Stages 1–8D)**.

---

## 1. Executive Summary & Overall Readiness Assessment

The **Singularity 2.0 — Golden-Hour Ambulance Routing & Hospital Pre-Alert (Mumbai Edition)** prototype implements a cohesive backend (FastAPI, SQLAlchemy 2.0, Alembic migrations `0001`–`0007`, HS256 JWT RBAC) and frontend (React 18, TypeScript, Vite, Tailwind CSS, Leaflet/OpenStreetMap) across Dispatcher, Hospital Staff, Ambulance Crew, and Admin workflows.

- **Overall Readiness:** **Prototype-Ready (Verified in SQLite + Mocked External APIs); NOT Production-Ready.**
- **Key Blockers to Production:** Live PostgreSQL execution has not yet been run on this host, clinical mappings/FCAW weights await clinician sign-off (`CLINICAL_GOVERNANCE.md`), and real Resend/PagerDuty/OSRM/Open-Meteo network calls were verified only via mocks.

---

## 2. End-to-End 15-Step Workflow Results

Verified via [test_stage8e_e2e.py](file:///C:/Projects/kc/backend/tests/test_stage8e_e2e.py) (`test_complete_15_step_golden_hour_workflow`):

| Step | Workflow Action | Result |
|---|---|---|
| 1–2 | Dispatcher authenticates & views hospital readiness/provenance | **PASS** (18 `SIMULATED` Mumbai hospitals returned) |
| 3 | Dispatcher creates emergency patient profile (`STROKE`) | **PASS** (201 Created, requirements resolved) |
| 4–6 | Batch routing + FCAW assessment + Explainable ranking | **PASS** (Traffic/heuristic disclosures present) |
| 7 | Dispatcher selects destination & sends pre-alert | **PASS** (`SIMULATED` delivery recorded, `EmergencyCase` created) |
| 8–10 | Hospital staff views incoming alert, acknowledges, updates prep to `READY` | **PASS** (`HospitalAcknowledgement` audit rows created) |
| 11–12 | Ambulance crew authenticates with `case_id`-scoped JWT & views assigned case | **PASS** (Sees only own case; unrelated cases return `403`) |
| 13 | Reroute evaluated (`PENDING_APPROVAL`) | **PASS** (Ambulance retains original destination until approval) |
| 14 | Dispatcher approves reroute | **PASS** (Old alert marked `DIVERTED`, new `PENDING` alert sent) |
| 15 | Audit logs preserve reroute history | **PASS** (`RerouteEvent` persisted with approver & timestamp) |

---

## 3. Security Findings, Severity & Remediation

| Finding | Severity | Status | Details |
|---|---|---|---|
| **Malformed `case_id` / `hospital_id` UUID claim in JWT** | **P1 (High)** | **FIXED** | `alerts.py` previously called `UUID(user.case_id)` / `UUID(user.hospital_id)` without catching `ValueError`, which would raise HTTP 500 on malformed tokens. Now returns `401 Unauthorized` (verified in `test_stage8e_e2e.py`). |
| **`unable-to-accept` failing with `409` if pending reroute exists** | **P1 (High)** | **FIXED** | `alerts.py` now catches `409` from `evaluate_case_rerouting` inside `unable-to-accept` so hospital staff rejections always succeed. |
| **Unconfirmed destination label in Ambulance UI** | **P1 (Safety)** | **FIXED** | `AmbulanceDashboardPage.tsx` now labels non-`PENDING`/non-`ACKNOWLEDGED` alerts as `Destination Not Confirmed (<STATUS>)` instead of `Authorized Destination Hospital`. |
| **Missing `iss`/`aud` JWT claims & login endpoint** | **P2 (Medium)** | **OPEN** | HS256 JWT validates `sub`, `role`, `exp`, `hospital_id`, `case_id`; `iss`/`aud` claims and a username/password `/auth/login` endpoint remain deferred. |
| **`AMBULANCE_CREW` hospital read scope** | **P2 (Low)** | **OPEN** | `AMBULANCE_CREW` can call `GET /hospitals/{id}` for any hospital UUID (no patient PII exposed, but could be tightened to case-linked hospitals). |

---

## 4. Database & PostgreSQL Verification Status

- **Alembic Chain:** `0001_stage2_hospitals` → `0007_stage7_alerts_rerouting (head)` verified clean.
- **PostgreSQL DDL Compilation:** Verified for all 11 tables (`hospitals`, `hospital_readiness`, `hospital_readiness_logs`, `patient_emergency_profiles`, `hospital_assessments`, `hospital_rankings`, `routing_assessments`, `emergency_cases`, `pre_alerts`, `hospital_acknowledgements`, `escalation_events`, `reroute_events`).
- **Live PostgreSQL Integration:** **UNVERIFIED** (`test_postgres_migrations_seed_and_end_to_end_crud` skipped because `POSTGRES_TEST_URL` is unset and no local PostgreSQL/Docker service is running).

---

## 5. Frontend Integration Findings

- **Role Protection & Navigation:** `DISPATCHER`, `HOSPITAL_STAFF`, `AMBULANCE_CREW`, and `ADMIN` routes and sidebar links are strictly separated; unauthorized routes render `403 — Access Denied`.
- **Offline & Stale Cache (`AmbulanceDashboardPage`):** Stores only non-PII operational snapshot in `sessionStorage`, displays `OFFLINE / CACHED` + `STALE CACHED DATA WARNING`, and provides `Retry Sync`.
- **Unsupported Actions Not Faked:** `Confirm Departure`, `Update Journey Status`, and `Report Arrival` are omitted because no backend `PATCH /cases/{id}/status` endpoint exists.
- **Build & TypeScript:** `tsc -b && vite build` passes with 0 errors.

---

## 6. External Service Reliability Findings

- **OSRM:** Bounded retries (timeouts/5xx/429 only), `OSRMCircuitBreaker` (`CLOSED` → `OPEN` → `HALF_OPEN`), and `FALLBACK_HAVERSINE` with explicit note that baseline OSRM duration is **not live traffic-aware**.
- **Open-Meteo:** Graceful `FALLBACK_UNAVAILABLE` on errors; rainfall/corridor penalties explicitly labeled as **prototype heuristics**, not verified road closures.
- **Resend & PagerDuty:** Explicit `SIMULATED` mode when API keys are unset; duplicate notification/escalation prevention (`409 Conflict` / idempotent polling).

---

## 7. Privacy & Data Integrity Findings

- No Aadhaar, full name, phone, or home address stored in `PatientEmergencyProfile` or `PreAlert.payload_snapshot`.
- `STALE` hospital readiness is automatically downgraded from `CONFIRMED` to `UNCONFIRMED`.
- `INELIGIBLE` and `UNVERIFIED` hospitals are never scored or recommended.
- All synthetic hospitals and demo profiles are explicitly labeled `SIMULATED`.

---

## 8. Test Commands & Exact Results

| Suite | Command | Exact Result |
|---|---|---|
| **Backend (`pytest`)** | `..\.venv\Scripts\pytest.exe -v` | **56 passed, 1 skipped** (live Postgres test skipped), 2 warnings |
| **Frontend (`vitest`)** | `npm test` | **16 passed** across 4 test files (`Stage8A` 5, `Stage8B` 4, `Stage8C` 4, `Stage8D` 3) |
| **Frontend Build** | `npm run build` | **Passed** (`tsc -b && vite build`, 2.43s) |

---

## 9. Verified vs. Simulated vs. Unverified Capabilities

- **Verified (Automated Tests):** RBAC/scoping, hospital CRUD/freshness/history, patient profiling/warnings, FCAW eligibility/scoring, 4-group ranking, pre-alert/ack/timeout/reroute state machines, circuit breaker, frontend routing/offline cache.
- **Simulated:** 18 Mumbai hospitals, 10 patient profiles, readiness simulator, Resend/PagerDuty `SIMULATED` modes, mocked OSRM/Open-Meteo HTTP transports in tests.
- **Unverified:** Live PostgreSQL migration/CRUD execution, live OSRM/Open-Meteo/Resend/PagerDuty network calls, clinician validation of mappings/weights/deadlines.

---

## 10. Prioritized Remediation List (Next Steps)

- **P0 (Critical):** Provision PostgreSQL and execute `POSTGRES_TEST_URL=... pytest -v`; obtain clinician sign-off on `CLINICAL_GOVERNANCE.md`.
- **P1 (Major):** Implement `/api/v1/auth/login` (with `iss`/`aud` JWT claims) and `PATCH /api/v1/cases/{id}/status` for ambulance departure/arrival tracking; run live staging smoke tests against OSRM, Open-Meteo, Resend, and PagerDuty.
- **P2 (Important):** Restrict `GET /hospitals/{id}` for `AMBULANCE_CREW` to case-linked hospitals; add DB-level pagination on `list_hospitals`/`search_hospitals`; add `GET /routing/assessments/{id}` to frontend Route Monitoring.
