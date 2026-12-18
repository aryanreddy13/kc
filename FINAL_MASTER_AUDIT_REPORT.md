# FINAL MASTER AUDIT REPORT — STAGES 1–8E
## Singularity 2.0: Golden-Hour Ambulance Routing & Hospital Pre-Alert (Mumbai Edition)

**Audit Date:** 2026-12-18  
**Audit Type:** Strictly read-only, independent source-code & test-suite verification across Stages 1–8E. No existing source files were modified.

---

## 1. Executive Summary

Singularity 2.0 has a complete, architecturally consistent prototype spanning **Stages 1–8E**:
- **Backend:** FastAPI + SQLAlchemy 2.0 + Alembic (`0001`–`0007`) + Pydantic v2 + stateless HS256 JWT RBAC (`DISPATCHER`, `HOSPITAL_STAFF`, `AMBULANCE_CREW`, `ADMIN`).
- **Frontend:** React 18 + TypeScript + Vite + Tailwind CSS v4 + React Router v6 + Leaflet/OpenStreetMap across Dispatcher, Hospital Staff, Ambulance Crew, and Admin roles.

**Overall Verdict:** All implemented prototype features are **integrated and passing automated unit/mocked-integration tests** (`56 passed, 1 skipped` in backend `pytest`; `16 passed` in frontend `vitest`; `0` TypeScript/Vite build errors). However, the system is **NOT production-ready** because live PostgreSQL execution, live external service calls (OSRM, Open-Meteo, Resend, PagerDuty), and formal clinician validation remain unverified.

---

## 2. Complete Stage-by-Stage Status Table

| Stage | Name | Status | Evidence & Notes |
|---|---|---|---|
| **Stage 1** | Project Architecture | **VERIFIED** | Modular backend/frontend separation; city-independent `services/fcaw/` core; Mumbai data isolated in `seeds/` and `weather_service.py`. |
| **Stage 2** | Hospital Database & Readiness | **PARTIALLY VERIFIED** | 18 fictional `SIMULATED` hospitals, `FRESH`/`AGING`/`STALE` logic, history logs, and `/hospitals` + `/simulation` APIs verified in SQLite; **live PostgreSQL execution NOT VERIFIED**. |
| **Stage 3** | Patient Emergency Profiling | **VERIFIED** | 10 categories, mandatory vs recommended tiers, patient overrides, non-blocking `validation_warnings`, 10 `SIMULATED` demo profiles verified. Prototype rules await clinician sign-off. |
| **Stage 4** | FCAW Engine | **VERIFIED** | Two-step hard eligibility filter + 6-factor weighted scoring, occupancy semantics, patient-specific infrastructure, incomplete handling verified. |
| **Stage 5** | Explainable Hospital Ranking | **VERIFIED** | 4-group ordering (`ELIGIBLE_COMPLETE`, `ELIGIBLE_INCOMPLETE`, `UNVERIFIED`, `INELIGIBLE`), tie-breakers, explanations, and immutable `hospital_rankings` persistence verified. |
| **Stage 6** | OSRM Routing & Weather/Flood | **PARTIALLY VERIFIED** | Bounded retries, `OSRMCircuitBreaker`, `FALLBACK_HAVERSINE`, `FALLBACK_UNAVAILABLE`, flood heuristics, and `GET /routing/assessments/{id}` verified via mocks; **live OSRM/Open-Meteo NOT VERIFIED**. |
| **Stage 7** | Pre-Alert, Ack & Rerouting | **PARTIALLY VERIFIED** | Pre-alerts, hospital-scoped acks/rejections, timeout worker, reroute approval/rejection/override verified in SQLite + mocks; **live Resend/PagerDuty delivery NOT VERIFIED**. |
| **Stage 8A** | Frontend Foundation | **VERIFIED** | Auth context, `apiRequest` (401/403/network), dark navy sidebar, role-filtered nav, provenance badges, responsive mobile drawer verified. |
| **Stage 8B** | Dispatcher Command Centre | **VERIFIED** | Overview metrics, `MumbaiOperationsMap`, `HospitalDetailDrawer`, case creation/filtering, 4-group matching, `RoutingPanel`, pre-alert & reroute approval/rejection verified. |
| **Stage 8C** | Hospital Staff Portal | **VERIFIED** | `/hospital`, `/hospital/incoming` (ack/reject/prep), `/hospital/readiness` (negative & unknown-vs-zero validation, cross-hospital `403`) verified. |
| **Stage 8D** | Ambulance Crew Dashboard | **VERIFIED** | `/ambulance` (`AMBULANCE_CREW` case-scoped JWT, explainability, pending reroute banner, offline `sessionStorage` cache + stale warning) verified. |
| **Stage 8E** | E2E Integration & Audit | **VERIFIED** | 15-step workflow (`test_stage8e_e2e.py`) and all Stage 8E audit checks verified in SQLite + mocks. |

---

## 3. Backend Audit Results

- **Architecture:** Clean separation across `core/`, `models/`, `schemas/`, `services/`, `services/fcaw/`, `seeds/`, and `api/v1/`. Zero circular dependencies.
- **API Endpoints:** All routers registered under `/api/v1`: `/health` (public), `/hospitals`, `/patients`, `/matching`, `/routing`, `/alerts`, `/rerouting`, `/simulation`. No duplicate route paths; `/hospitals/search` is properly ordered before `/hospitals/{hospital_id}`.
- **Error Handling & Validation:** Pydantic v2 enforces non-negative counts, coordinate bounds, and enum values. `get_routing_assessment` catches `SQLAlchemyError` without leaking raw DB traces.
- **Deprecation Warning:** `backend/app/api/v1/hospitals.py` (`update_hospital_readiness` handler) uses `HTTP_422_UNPROCESSABLE_ENTITY` (1 Starlette warning in pytest).

---

## 4. Frontend Audit Results

- **Build & Type Safety:** `tsc -b && vite build` passes with 0 errors (`dist/` built in 10.04s).
- **API Integration:** All UI pages use `services/domainServices.ts` -> `apiRequest` (`apiClient.ts`). No fabricated scores or fake journey actions.
- **Auth Mechanism:** `LoginPage.tsx` authenticates via backend-signed Bearer JWT tokens because no `/api/v1/auth/login` endpoint exists in the backend.
- **Test Mocks:** Vitest suite mocks `globalThis.fetch` and `react-leaflet` SVG/DOM primitives for `jsdom` compatibility; does not prove live browser-to-Postgres E2E.

---

## 5. FCAW & Clinical Logic Audit

- **Eligibility Gating (`app/services/fcaw/eligibility.py`):** Correctly isolates `INELIGIBLE` and `UNVERIFIED` hospitals so they never receive a suitability score or recommendation. `STALE` readiness automatically downgrades `CONFIRMED` to `UNCONFIRMED`.
- **Six-Factor Scoring (`app/services/fcaw/scoring.py`):** Weights sum to `100.0%` (`30/20/20/15/10/5`). `predicted_capacity_at_arrival_pct` is consistently treated as occupancy `%` (`100 - occ`). Missing ETA or missing predicted capacity marks `is_complete = False` and `overall_score = None`.
- **Prototype Assumptions (`CLINICAL_GOVERNANCE.md`):** `_BASELINE_ED_ITEMS`, `EDStatus.LIMITED` eligibility, category mappings, and FCAW weights are unvalidated prototype defaults awaiting clinician sign-off.

---

## 6. Database & Migration Audit

- **Alembic Chain:** Linear chain `0001_stage2_hospitals` → `0007_stage7_alerts_rerouting (head)`.
- **PostgreSQL Compatibility:** DDL compilation (`CreateTable`, `CreateIndex`) verified via SQLAlchemy's `postgresql` dialect for all 12 tables.
- **Live PostgreSQL Status:** **NOT VERIFIED** (`psql` and `docker` are unavailable on this host; `test_postgres_migrations_seed_and_end_to_end_crud` skipped).

---

## 7. Security Audit

- **JWT & RBAC (`app/core/security.py`):** HS256 JWT signature and `exp` verified; `AUTH_SECRET_KEY` loaded from env (ephemeral random fallback if unset).
- **Isolation:**
  - `HOSPITAL_STAFF` scoped to `user.hospital_id` on `/alerts/hospital/incoming`, `/alerts/pre-alerts/{id}*`, and `PATCH /hospitals/{id}/readiness`.
  - `AMBULANCE_CREW` scoped to `user.case_id` on `GET /alerts/pre-alerts` and `GET /rerouting/cases/{id}/history`.
- **Remaining Security Gaps:** See Section 11 (P1/P2 findings).

---

## 8. Integration & E2E Audit

- **15-Step E2E Workflow (`backend/tests/test_stage8e_e2e.py`):** **PASS** (Dispatcher → Hospital Readiness → Patient Profile → Routing → FCAW → Ranking → Pre-Alert → Hospital Ack/Prep → Ambulance Crew Isolation → Reroute Pending → Dispatcher Approval → Diverted/New Alert → Audit History).
- **Consequential Actions:** Dispatcher pre-alert dispatch, reroute approve/reject/override, hospital ack/reject, and readiness save are all gated by `ConfirmDialog` in the UI and require explicit backend calls.

---

## 9. Automated Test Results

| Check | Command | Exact Result |
|---|---|---|
| **Backend Tests** | `..\.venv\Scripts\pytest.exe -v` | **56 passed, 1 skipped** (live Postgres test skipped), 2 warnings, 6.17s |
| **Alembic Head/History** | `..\.venv\Scripts\alembic.exe heads; alembic history` | `0007_stage7_alerts_rerouting (head)`, 7 linear revisions |
| **Frontend Tests** | `npm test` (`vitest run`) | **16 passed** (4 files: `Stage8A` 5, `Stage8B` 4, `Stage8C` 4, `Stage8D` 3), 4.89s |
| **Frontend Build** | `npm run build` (`tsc -b && vite build`) | **Passed** (0 TS errors, `dist/` built in 10.04s) |

---

## 10. Missing or Incomplete Functionality

1. **User Login & Identity Store (`POST /api/v1/auth/login`):** No username/password or IdP login endpoint exists; users must paste a backend-signed JWT.
2. **Ambulance Journey Status Updates (`PATCH /api/v1/cases/{id}/status`):** No backend endpoint for confirming departure, updating en-route status, or reporting arrival.
3. **Live PostgreSQL Execution:** Deferred until PostgreSQL/Docker is provisioned.
4. **Frontend README Documentation:** `README.md` documents Stages 2–7 backend setup, but omits Stage 8A–8D frontend setup/run/test commands.

---

## 11. Prioritized Findings & Vulnerabilities (P0 / P1 / P2 / P3)

### P0 — Critical Pre-Production Blockers
1. **[P0] Live PostgreSQL Migration & Integration Unverified**
   - *File/Function:* `backend/tests/test_postgres_integration.py::test_postgres_migrations_seed_and_end_to_end_crud`
   - *Explanation:* All runtime DB tests ran on in-memory SQLite; PostgreSQL transactions, constraints, and Alembic `upgrade`/`downgrade` have not run on a live server.
   - *Evidence:* `pytest` output shows `SKIPPED (POSTGRES_TEST_URL not set)`.
   - *Recommended Correction:* Provision PostgreSQL 16 (via `docker-compose.yml`), run `alembic upgrade head`, `python -m app.seeds.seed`, and `POSTGRES_TEST_URL=... pytest -m postgres -v`.

2. **[P0] Unvalidated Prototype Clinical Rules & Weights**
   - *File/Function:* `backend/app/services/clinical_mapping.py`, `backend/app/services/fcaw/weights.py`, `eligibility.py`
   - *Explanation:* Category mappings, `_BASELINE_ED_ITEMS`, `EDStatus.LIMITED` eligibility, and 30/20/20/15/10/5 weights are unvalidated prototype assumptions.
   - *Evidence:* Documented in `CLINICAL_GOVERNANCE.md`.
   - *Recommended Correction:* Conduct formal emergency-physician review and sign-off before any clinical pilot.

### P1 — Major Functionality & Security Gaps
3. **[P1] Missing Authentication Login Endpoint & JWT `iss`/`aud` Validation**
   - *File/Function:* `backend/app/core/security.py::decode_access_token`, `frontend/src/pages/LoginPage.tsx`
   - *Explanation:* No `/api/v1/auth/login` endpoint exists; `decode_access_token` does not validate `iss`/`aud` claims.
   - *Evidence:* `router.py` has no `/auth` router; `LoginPage.tsx` accepts raw JWT input.
   - *Recommended Correction:* Add user/credential store or OIDC/IdP integration with `/api/v1/auth/login` and enforce `iss`/`aud` checks.

4. **[P1] Missing Ambulance Journey Status Endpoint**
   - *File/Function:* `backend/app/models/stage7.py::EmergencyCase`, `frontend/src/pages/ambulance/AmbulanceDashboardPage.tsx`
   - *Explanation:* `EmergencyCase.case_status` exists in DB, but no API endpoint updates departure/en-route/arrival state.
   - *Evidence:* `rerouting.py` and `alerts.py` expose no `PATCH /cases/{id}/status`.
   - *Recommended Correction:* Add `PATCH /api/v1/cases/{case_id}/status` scoped to `AMBULANCE_CREW` (`case_id`) and `DISPATCHER`/`ADMIN`.

5. **[P1] Live External Service Integration Unverified**
   - *File/Function:* `routing_service.py`, `weather_service.py`, `notification_service.py`, `escalation_service.py`
   - *Explanation:* OSRM, Open-Meteo, Resend, and PagerDuty were verified only via `httpx.MockTransport` and `SIMULATED` mode.
   - *Evidence:* `test_routing_weather.py` and `test_stage7_alerts_rerouting.py` use mocks.
   - *Recommended Correction:* Run staging smoke tests with real sandbox credentials for Resend/PagerDuty and live OSRM/Open-Meteo endpoints.

### P2 — Important Improvements
6. **[P2] `AMBULANCE_CREW` Unscoped `GET /hospitals/{id}`**
   - *File/Function:* `backend/app/api/v1/hospitals.py::get_hospital`
   - *Explanation:* `AMBULANCE_CREW` can fetch any hospital by UUID, not only hospitals linked to their `case_id`.
   - *Evidence:* `get_hospital` checks `require_roles(..., AMBULANCE_CREW, ...)` without checking `user.case_id`.
   - *Recommended Correction:* Optionally restrict `AMBULANCE_CREW` to their case's current/proposed hospital IDs.

7. **[P2] In-Memory Pagination & Missing Frontend README Docs**
   - *File/Function:* `backend/app/services/hospital_service.py::list_hospitals`, `README.md`
   - *Explanation:* `list_hospitals` slices in Python after fetching rows; `README.md` lacks Stage 8 frontend setup/run commands.
   - *Recommended Correction:* Push `limit`/`offset` into SQL queries where filters allow, and add frontend setup docs to `README.md`.

### P3 — Optional Enhancements
8. **[P3] Deprecation Warnings in Tests**
   - *File/Function:* `backend/app/api/v1/hospitals.py` (`HTTP_422_UNPROCESSABLE_ENTITY`), `Stage8D.test.tsx` (`act(...)` warnings).
   - *Recommended Correction:* Update to `HTTP_422_UNPROCESSABLE_CONTENT` and wrap async effect updates in `waitFor` cleanly.

---

## 12. Environment Setup Prerequisites

- Python 3.11+, Node.js 20+ (tested on v24.14.0), npm 10+
- PostgreSQL 16 (or Docker Desktop for `docker compose up -d postgres`)
- Optional external keys for live mode: `RESEND_API_KEY`, `PAGERDUTY_ROUTING_KEY` (system runs in `SIMULATED` mode if omitted)

---

## 13. Exact Commands Required for Future Setup

```powershell
# 1. Start PostgreSQL & configure env
copy .env.example .env
docker compose up -d postgres

# 2. Backend setup, migrations & seed
cd backend
..\.venv\Scripts\activate
alembic upgrade head
python -m app.seeds.seed
uvicorn app.main:app --reload

# 3. Frontend setup & dev server (new terminal)
cd frontend
copy .env.example .env
npm install
npm run dev
```

---

## 14. Production-Readiness Assessment

**NOT PRODUCTION-READY.** While the prototype architecture, RBAC boundaries, explainability, and safety guardrails are sound, production deployment requires: (1) live PostgreSQL verification, (2) clinician sign-off on `CLINICAL_GOVERNANCE.md`, (3) `/api/v1/auth/login` identity management, and (4) live external-service staging verification.

---

## 15. Final Recommendations & Verdict

- **Is the complete application implemented?** Yes, for prototype Stages 1–8E (backend + React frontend + tests).
- **Is the architecture consistent?** Yes; clean domain boundaries, zero circular dependencies, city-independent FCAW/ranking core.
- **Are all stages correctly integrated?** Yes; verified end-to-end by `test_stage8e_e2e.py` and the Stage 8A–8D frontend suites.
- **What is genuinely verified?** All 56 backend unit/API/E2E tests (SQLite + mocked HTTP), Alembic `0001`–`0007` chain, PostgreSQL DDL compilation, all 16 frontend Vitest tests, and TypeScript/Vite production build.
- **What still requires local environment setup?** Live PostgreSQL/Docker execution and live OSRM/Open-Meteo/Resend/PagerDuty credentials.
- **What must be fixed before production?** All P0 and P1 items listed in Section 11.
