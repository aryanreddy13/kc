# Stage 7 Implementation Report
## Hospital Pre-Alert, Acknowledgement & Dynamic Emergency Rerouting

**Date:** 2026-12-18  
**Scope:** Stage 7 implementation only (Stage 8 frontend not started; clinical mappings and FCAW weights unchanged).

---

## 1. Architecture Changes
- Extended the modular FastAPI domain architecture with Stage 7 services (`notification_service.py`, `escalation_service.py`, `alert_service.py`, `rerouting_service.py`, `background_worker.py`) and API routers (`/api/v1/alerts`, `/api/v1/rerouting`).
- Reused Stage 2 (`Hospital`, `HospitalReadiness`), Stage 3 (`PatientEmergencyProfile`), Stage 4 (`create_fcaw_assessment`), Stage 5 (`create_ranking_from_assessment`), and Stage 6 (`get_osrm_route`, `fetch_weather_for_location`, `detect_flood_corridors`) without duplicating matching, scoring, or routing logic.
- Added `hospital_id` claim support to HS256 JWT tokens (`app/core/security.py`) for hospital-staff tenant isolation.

---

## 2. Files Created and Modified
- **Created:**
  - [stage7.py (models)](file:///C:/Projects/kc/backend/app/models/stage7.py) — `EmergencyCase`, `PreAlert`, `HospitalAcknowledgement`, `EscalationEvent`, `RerouteEvent`
  - [0007_create_stage7_alerts_and_rerouting.py](file:///C:/Projects/kc/backend/alembic/versions/0007_create_stage7_alerts_and_rerouting.py) — Alembic migration `0007_stage7_alerts_rerouting`
  - [stage7.py (schemas)](file:///C:/Projects/kc/backend/app/schemas/stage7.py) — Request/response schemas for alerts, acknowledgements, escalations, rerouting, and background polling
  - [notification_service.py](file:///C:/Projects/kc/backend/app/services/notification_service.py) — Resend email integration + `SIMULATED` fallback
  - [escalation_service.py](file:///C:/Projects/kc/backend/app/services/escalation_service.py) — PagerDuty Events API v2 integration + `SIMULATED` fallback
  - [alert_service.py](file:///C:/Projects/kc/backend/app/services/alert_service.py) — Pre-alert creation, duplicate prevention, staff-scoped acknowledgements, and escalations
  - [rerouting_service.py](file:///C:/Projects/kc/backend/app/services/rerouting_service.py) — Dynamic reassessment, explainable reroute proposals, approval/rejection/manual-override, and loop safeguards
  - [background_worker.py](file:///C:/Projects/kc/backend/app/services/background_worker.py) — Idempotent timeout & escalation polling worker
  - [alerts.py (API)](file:///C:/Projects/kc/backend/app/api/v1/alerts.py) & [rerouting.py (API)](file:///C:/Projects/kc/backend/app/api/v1/rerouting.py)
  - [test_stage7_alerts_rerouting.py](file:///C:/Projects/kc/backend/tests/test_stage7_alerts_rerouting.py)
- **Modified:**
  - [config.py](file:///C:/Projects/kc/backend/app/core/config.py), [.env.example](file:///C:/Projects/kc/.env.example), [security.py](file:///C:/Projects/kc/backend/app/core/security.py), [__init__.py (models)](file:///C:/Projects/kc/backend/app/models/__init__.py), [router.py](file:///C:/Projects/kc/backend/app/api/v1/router.py), [conftest.py](file:///C:/Projects/kc/backend/tests/conftest.py), [README.md](file:///C:/Projects/kc/README.md)

---

## 3. Database Migrations
- Migration `0007_stage7_alerts_rerouting` (revises `0006_stage6_routing`) creates `emergency_cases`, `pre_alerts`, `hospital_acknowledgements`, `escalation_events`, and `reroute_events` with foreign keys, unique `case_ref`, and indexes on `case_id`, `hospital_id`, `status`, `expires_at`, and `approval_status`.
- Verified via `alembic heads` (`0007_stage7_alerts_rerouting (head)`) and PostgreSQL `CreateTable` DDL compilation. Live PostgreSQL execution remains deferred.

---

## 4. API Documentation
Implemented under `/api/v1`:
- **Pre-alerts:** `POST /alerts/pre-alerts`, `GET /alerts/pre-alerts`, `GET /alerts/pre-alerts/{id}`, `POST /alerts/pre-alerts/{id}/send`, `POST /alerts/pre-alerts/{id}/cancel`
- **Hospital acknowledgement:** `GET /alerts/hospital/incoming`, `POST /alerts/pre-alerts/{id}/acknowledge`, `POST /alerts/pre-alerts/{id}/unable-to-accept`, `PATCH /alerts/pre-alerts/{id}/preparation`
- **Escalation & Polling:** `POST /alerts/pre-alerts/{id}/escalate`, `GET /alerts/pre-alerts/{id}/escalations`, `POST /alerts/process-timeouts`
- **Rerouting:** `POST /rerouting/evaluate/{case_id}`, `GET /rerouting/cases/{case_id}/history`, `POST /rerouting/events/{id}/approve`, `POST /rerouting/events/{id}/reject`, `POST /rerouting/events/{id}/manual-override`

---

## 5. Resend Integration
- Configured via `RESEND_API_KEY`, `RESEND_FROM_EMAIL`, `RESEND_BASE_URL`, `RESEND_TIMEOUT_SECONDS`.
- Formats PII-free HTML pre-alert emails (case reference, emergency category, severity, age category, vitals/symptoms, ETA & provenance, preparation requirements, suitability score).
- Persists `external_message_id` and `delivery_status` (`SENT` / `FAILED` / `SIMULATED`). Prevents duplicate sends (`409 Conflict`).

---

## 6. PagerDuty Integration
- Configured via `PAGERDUTY_ROUTING_KEY`, `PAGERDUTY_EVENTS_URL`, `PAGERDUTY_TIMEOUT_SECONDS`.
- Triggers Events API v2 alerts with `dedup_key = f"pre-alert-{alert.id}"` on timeout or manual escalation, persisting `EscalationEvent` rows and preventing duplicate active escalations.

---

## 7. Acknowledgement Workflow
- Supports `PENDING`, `ACKNOWLEDGED`, `UNABLE_TO_ACCEPT`, `DIVERTED`, `TIMED_OUT`, `CANCELLED`.
- Configurable prototype deadlines: `CRITICAL` (30s), `HIGH` (60s), `NORMAL` (120s) — demonstration defaults, not clinically validated SLAs.
- Records `HospitalAcknowledgement` audit rows with `staff_id`, `hospital_id`, `preparation_status`, `notes`, and `responded_at`.

---

## 8. Rerouting Workflow
- `evaluate_case_rerouting` re-runs Stage 4 FCAW + Stage 5 Ranking + Stage 6 OSRM/Open-Meteo ETAs, excludes unavailable/rejecting/stale hospitals, and generates data-driven explanations pending dispatcher approval.
- `approve_reroute_event` diverts the previous hospital's active pre-alerts, updates `EmergencyCase.current_hospital_id`, increments `reroute_count`, and sends a new pre-alert to the approved hospital.
- `reject_reroute_event` preserves the current destination; `manual_override_reroute_event` records the override reason and switches destination.

---

## 9. Security & Safety Controls
- **Hospital Staff Isolation:** `HOSPITAL_STAFF` tokens require a matching `hospital_id` claim; cross-hospital alert access returns `403 Forbidden`.
- **PII Minimization:** Pre-alert payloads exclude patient names, addresses, phone numbers, and Aadhaar.
- **Safeguards:** Never auto-redirects on timeout; never recommends `INELIGIBLE`/`UNVERIFIED` hospitals; prevents duplicate pending reroutes (`409`) and infinite reroute loops (`max_reroutes_per_case = 5`).

---

## 10. Environment Variables
Added to `.env.example`: `RESEND_API_KEY`, `RESEND_FROM_EMAIL`, `PAGERDUTY_ROUTING_KEY`, `ACK_DEADLINE_NORMAL_SECONDS`, `ACK_DEADLINE_HIGH_SECONDS`, `ACK_DEADLINE_CRITICAL_SECONDS`.

---

## 11. Simulation vs. Real Integration
- When `RESEND_API_KEY` or `PAGERDUTY_ROUTING_KEY` is unset, the system explicitly records `notification_mode = SIMULATED` / `escalation_provider = SIMULATED` and never claims real delivery.

---

## 12. Test Results
- **`..\.venv\Scripts\pytest.exe -v`:** **54 passed, 1 skipped** in 3.30s (all Stage 2–6 tests + 8 new Stage 7 tests; 1 skipped test is the gated live PostgreSQL test `test_postgres_migrations_seed_and_end_to_end_crud`).
- **`alembic heads`:** `0007_stage7_alerts_rerouting (head)`.

---

## 13. Remaining Limitations
- Live PostgreSQL migration/CRUD execution remains deferred until a PostgreSQL instance is provisioned.
- Background polling is exposed as an idempotent service/endpoint (`POST /api/v1/alerts/process-timeouts`) ready to be scheduled on a timer/worker loop without Redis/Celery.
- Prototype acknowledgement deadlines and clinical/FCAW defaults await clinician validation.
