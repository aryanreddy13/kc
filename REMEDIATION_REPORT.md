# Stage 1–6 Remediation Report

**Date:** 2026-12-18  
**Scope:** Approved P0/P1 remediation findings from `PROJECT_AUDIT_REPORT.md` (Stages 1–6 only; Stage 7 and Stage 8 not started).

---

## 1. Remediation Findings & Implementation Status

| Finding | Priority | Status | Summary |
|---|---|---|---|
| **Authentication, RBAC & Restrictive CORS** | P1 | **IMPLEMENTED & VERIFIED** | Stateless HS256 JWT auth (`UserRole`: `DISPATCHER`, `HOSPITAL_STAFF`, `ADMIN`), endpoint RBAC enforcement, env-based secret & `CORSMiddleware`. |
| **PostgreSQL Integration Verification** | P0 | **IMPLEMENTED, LIVE EXECUTION SKIPPED** | Added `tests/test_postgres_integration.py` (Alembic clean-slate `upgrade head`, seeding, JSON/UUID/relationship CRUD). Skipped locally because neither PostgreSQL nor Docker is installed/running (`POSTGRES_TEST_URL` unset). |
| **Routing Assessment Retrieval** | P1 | **IMPLEMENTED & VERIFIED** | Added `GET /api/v1/routing/assessments/{assessment_id}` with 404 handling and safe `SQLAlchemyError` handling. |
| **OSRM Resilience & Disclosures** | P1 | **IMPLEMENTED & VERIFIED** | Added bounded retries with exponential backoff (retryable timeouts/5xx/429 only), thread-safe `OSRMCircuitBreaker`, and explicit traffic-unawareness & flood-heuristic notes. |
| **Clinical Governance Documentation** | P0 | **IMPLEMENTED** | Created `CLINICAL_GOVERNANCE.md` documenting all unvalidated prototype assumptions awaiting clinician sign-off. |

---

## 2. Files Changed and Why

- **Created:**
  - [security.py](file:///C:/Projects/kc/backend/app/core/security.py) — HS256 JWT creation/verification and `require_roles(...)` RBAC dependency.
  - [CLINICAL_GOVERNANCE.md](file:///C:/Projects/kc/CLINICAL_GOVERNANCE.md) — Unvalidated prototype clinical mappings, eligibility assumptions, FCAW weights, and flood heuristics awaiting clinician review.
  - [test_security_auth.py](file:///C:/Projects/kc/backend/tests/test_security_auth.py) — Tests for 401 unauthenticated/tampered/expired, 403 unauthorized role, permitted roles, and restrictive CORS.
  - [test_postgres_integration.py](file:///C:/Projects/kc/backend/tests/test_postgres_integration.py) — Live PostgreSQL integration test suite (gated on `POSTGRES_TEST_URL`).
- **Modified:**
  - [config.py](file:///C:/Projects/kc/backend/app/core/config.py) & [.env.example](file:///C:/Projects/kc/.env.example) — Added `auth_secret_key` (ephemeral random default if unset, never hardcoded prod secret), `auth_token_expire_minutes`, `cors_allowed_origins`, and OSRM retry/circuit-breaker settings.
  - [main.py](file:///C:/Projects/kc/backend/app/main.py) — Added restrictive `CORSMiddleware`.
  - [hospitals.py](file:///C:/Projects/kc/backend/app/api/v1/hospitals.py), [simulation.py](file:///C:/Projects/kc/backend/app/api/v1/simulation.py), [patients.py](file:///C:/Projects/kc/backend/app/api/v1/patients.py), [matching.py](file:///C:/Projects/kc/backend/app/api/v1/matching.py), [routing.py (API)](file:///C:/Projects/kc/backend/app/api/v1/routing.py) — Enforced RBAC on all sensitive endpoints; added `GET /api/v1/routing/assessments/{assessment_id}`.
  - [routing_service.py](file:///C:/Projects/kc/backend/app/services/routing_service.py) & [routing.py (schemas)](file:///C:/Projects/kc/backend/app/schemas/routing.py) — Added bounded retries, `OSRMCircuitBreaker`, and `traffic_awareness_note` / `flood_heuristic_note`.
  - [conftest.py](file:///C:/Projects/kc/backend/tests/conftest.py) & [test_routing_weather.py](file:///C:/Projects/kc/backend/tests/test_routing_weather.py) — Added real Bearer JWT auth to test clients and resilience/retrieval tests.

---

## 3. Database & Migration Verification Results

- **`alembic heads`:** `0006_stage6_routing (head)`
- **`alembic history`:** Verified linear chain `0001_stage2_hospitals` → `0002_stage3_patient_profiles` → `0003_patient_validation_warnings` → `0004_stage4_assessments` → `0005_stage5_rankings` → `0006_stage6_routing (head)`.
- **Live PostgreSQL Integration:** **Unverified / Skipped** (`test_postgres_migrations_seed_and_end_to_end_crud` skipped because `POSTGRES_TEST_URL` is not set and no PostgreSQL server/Docker is running on this host).

---

## 4. Test Commands & Exact Results

- **`..\.venv\Scripts\pytest.exe -v`** (executed from `c:\Projects\kc\backend`):
  - **46 passed, 1 skipped, 2 warnings in 2.03s**
  - The 1 skipped test is `tests/test_postgres_integration.py::test_postgres_migrations_seed_and_end_to_end_crud`.
  - All 40 existing Stage 2–6 tests passed with real JWT Bearer authentication enabled.

---

## 5. Security Tests & Results (`test_security_auth.py`)

- `test_unauthenticated_requests_rejected_with_401`: **PASSED** (`GET /api/v1/health` = 200; protected routes = 401).
- `test_tampered_and_expired_tokens_rejected`: **PASSED** (tampered & expired JWTs = 401).
- `test_rbac_enforces_role_boundaries`: **PASSED** (`DISPATCHER` blocked from `PATCH /readiness` and `POST /simulation/run` with 403; `HOSPITAL_STAFF` blocked from `/patients/profiles` and `/simulation/run` with 403; `ADMIN` permitted).
- `test_cors_restrictive_origins`: **PASSED** (`http://localhost:5173` allowed; `https://evil.example.com` rejected).

---

## 6. Routing Resilience Test Results (`test_routing_weather.py`)

- `test_osrm_retries_non_retryable_4xx_and_circuit_breaker_recovery`: **PASSED**
  - Retryable HTTP `503` retried and succeeded on 2nd attempt.
  - Non-retryable HTTP `400` failed immediately without retrying (`1` attempt).
  - Timeout/failure tripped `OSRMCircuitBreaker` to `OPEN`, short-circuiting subsequent requests to `FALLBACK_HAVERSINE`.
  - After recovery timeout (`HALF_OPEN`), successful OSRM response reset breaker to `CLOSED`.
- `test_get_routing_assessment_handles_db_error_safely`: **PASSED** (returns HTTP 500 without leaking raw SQLAlchemy exception text).

---

## 7. Remaining Limitations & Unverified Items

1. **Live PostgreSQL execution:** Must be run in an environment with PostgreSQL (`POSTGRES_TEST_URL=... pytest -v`).
2. **User login/identity store:** Token issuance (`create_access_token`) is implemented as a core security utility; a full user account table/IdP login endpoint is deferred.
3. **Live OSRM & Open-Meteo network calls:** Verified via `httpx.MockTransport` in tests, not against live public endpoints in the sandbox.

---

## 8. Clinical Assumptions Still Awaiting Clinician Approval

All items documented in [CLINICAL_GOVERNANCE.md](file:///C:/Projects/kc/CLINICAL_GOVERNANCE.md) remain **unvalidated prototype assumptions** awaiting qualified clinician review:
- Category-to-capability mappings across all 10 emergency categories
- `_BASELINE_ED_ITEMS` bedside equipment assumption and `EDStatus.LIMITED` eligibility treatment
- FCAW prototype weights (30/20/20/15/10/5) and factor scoring curves
- `DataReliabilityAssumptions` and Mumbai flood-corridor rainfall heuristics
