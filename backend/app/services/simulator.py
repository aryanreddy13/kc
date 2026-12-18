import random
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.models.enums import ConfirmationStatus, DataSource, EDStatus
from app.models.hospital import Hospital
from app.schemas.hospital import SimulationResultResponse
from app.seeds.mumbai_hospitals import get_fictional_mumbai_hospitals
from app.services.freshness import compute_data_freshness
from app.services.hospital_service import compute_capacity_metrics, create_readiness_log


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def run_simulation(
    db: Session,
    *,
    seed: int | None = None,
    hospital_ids: list[UUID] | None = None,
    simulate_stale_count: int = 0,
) -> SimulationResultResponse:
    """Simulate realistic fluctuations in hospital readiness and record history logs."""
    rng = random.Random(seed)
    stmt = select(Hospital).options(selectinload(Hospital.readiness))
    if hospital_ids:
        stmt = stmt.where(Hospital.id.in_(hospital_ids))

    hospitals = list(db.scalars(stmt.order_by(Hospital.hospital_code)).all())
    if not hospitals:
        return SimulationResultResponse(
            updated_hospitals=0,
            logs_created=0,
            stale_simulated=0,
            data_source=DataSource.SIMULATED,
            message="No matching hospitals found for simulation.",
        )

    stale_targets: set[UUID] = set()
    if simulate_stale_count > 0:
        sample_size = min(simulate_stale_count, len(hospitals))
        stale_targets = {h.id for h in rng.sample(hospitals, sample_size)}

    now = datetime.now(timezone.utc)
    updated_count = 0
    logs_count = 0

    for h in hospitals:
        r = h.readiness
        if r is None:
            continue

        # 1. Bed & ventilator fluctuations bounded by static totals
        r.available_icu_beds = _clamp(
            r.available_icu_beds + rng.randint(-3, 3), 0, h.total_icu_beds
        )
        r.available_emergency_beds = _clamp(
            r.available_emergency_beds + rng.randint(-4, 4), 0, h.total_emergency_beds
        )
        r.available_ventilators = _clamp(
            r.available_ventilators + rng.randint(-2, 2), 0, h.total_ventilators
        )
        r.available_operation_theatres = _clamp(
            r.available_operation_theatres + rng.randint(-1, 1), 0, h.total_operation_theatres
        )

        # 2. Specialist & HR fluctuations
        updated_specialists = dict(r.specialists_on_duty)
        for dept in h.specialist_departments:
            cur = updated_specialists.get(dept, 1)
            updated_specialists[dept] = _clamp(cur + rng.randint(-1, 1), 0, 5)
        r.specialists_on_duty = updated_specialists
        r.on_duty_doctors = _clamp(r.on_duty_doctors + rng.randint(-2, 2), 1, 30)
        r.specialist_response_time_mins = _clamp(
            h.baseline_specialist_response_time_mins + rng.randint(-3, 8), 3, 45
        )
        r.emergency_team_ready = h.ed_status != EDStatus.CLOSED and rng.random() > 0.05
        r.trauma_team_ready = h.has_trauma_care and rng.random() > 0.1

        # 3. Equipment availability fluctuations (only if hospital has the modality)
        r.ct_available = h.has_ct_scan and (rng.random() > 0.08)
        r.mri_available = h.has_mri and (rng.random() > 0.12)
        r.xray_available = h.has_xray and (rng.random() > 0.03)
        r.oxygen_available = h.has_oxygen_supply and (rng.random() > 0.02)

        # 4. Incoming patients & capacity prediction
        r.incoming_patients = _clamp(r.incoming_patients + rng.randint(-2, 3), 0, 12)
        current_pct, predicted_pct = compute_capacity_metrics(
            h, r.available_icu_beds, r.available_emergency_beds, r.incoming_patients
        )
        r.current_capacity_pct = current_pct
        r.predicted_capacity_at_arrival_pct = predicted_pct

        # 5. Timestamp, data source, and freshness (optionally backdated to simulate STALE)
        if h.id in stale_targets:
            stale_offset = settings.freshness_stale_threshold_minutes + rng.randint(10, 90)
            update_ts = now - timedelta(minutes=stale_offset)
            r.confirmation_status = ConfirmationStatus.UNCONFIRMED
        else:
            update_ts = now
            r.confirmation_status = (
                ConfirmationStatus.DIVERTING
                if r.available_icu_beds == 0 and r.available_emergency_beds == 0
                else ConfirmationStatus.CONFIRMED
            )

        r.last_updated_at = update_ts
        r.data_source = DataSource.SIMULATED
        r.data_freshness = compute_data_freshness(update_ts, now=now)

        create_readiness_log(
            db, r, change_reason="SIMULATION_TICK", recorded_at=now
        )
        updated_count += 1
        logs_count += 1

    db.commit()
    return SimulationResultResponse(
        updated_hospitals=updated_count,
        logs_created=logs_count,
        stale_simulated=len(stale_targets),
        data_source=DataSource.SIMULATED,
        message=(
            f"Simulated readiness update for {updated_count} fictional Mumbai hospitals "
            f"({len(stale_targets)} marked STALE)."
        ),
    )


def reset_simulation(db: Session) -> SimulationResultResponse:
    """Reset seeded fictional hospitals back to their baseline readiness values."""
    baselines = {h.hospital_code: h for h in get_fictional_mumbai_hospitals()}
    hospitals = list(
        db.scalars(select(Hospital).options(selectinload(Hospital.readiness))).all()
    )
    now = datetime.now(timezone.utc)
    updated_count = 0
    logs_count = 0

    for h in hospitals:
        baseline = baselines.get(h.hospital_code)
        r = h.readiness
        if baseline is None or baseline.initial_readiness is None or r is None:
            continue

        init_r = baseline.initial_readiness
        h.ed_status = baseline.ed_status
        r.available_icu_beds = init_r.available_icu_beds
        r.available_emergency_beds = init_r.available_emergency_beds
        r.available_ventilators = init_r.available_ventilators
        r.oxygen_available = init_r.oxygen_available
        r.available_operation_theatres = init_r.available_operation_theatres
        r.ct_available = init_r.ct_available
        r.mri_available = init_r.mri_available
        r.xray_available = init_r.xray_available
        r.blood_bank_available = init_r.blood_bank_available
        r.blood_groups_available = dict(init_r.blood_groups_available)
        r.specialists_on_duty = dict(init_r.specialists_on_duty)
        r.on_duty_doctors = init_r.on_duty_doctors
        r.emergency_team_ready = init_r.emergency_team_ready
        r.trauma_team_ready = init_r.trauma_team_ready
        r.specialist_response_time_mins = init_r.specialist_response_time_mins
        r.incoming_patients = init_r.incoming_patients

        current_pct, predicted_pct = compute_capacity_metrics(
            h, r.available_icu_beds, r.available_emergency_beds, r.incoming_patients
        )
        r.current_capacity_pct = current_pct
        r.predicted_capacity_at_arrival_pct = predicted_pct
        r.last_updated_at = now
        r.data_source = DataSource.SIMULATED
        r.data_freshness = compute_data_freshness(now, now=now)
        r.confirmation_status = init_r.confirmation_status

        create_readiness_log(db, r, change_reason="SIMULATION_RESET", recorded_at=now)
        updated_count += 1
        logs_count += 1

    db.commit()
    return SimulationResultResponse(
        updated_hospitals=updated_count,
        logs_created=logs_count,
        stale_simulated=0,
        data_source=DataSource.SIMULATED,
        message=f"Reset {updated_count} fictional Mumbai hospitals to baseline readiness.",
    )
