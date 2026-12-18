from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.enums import (
    ConfirmationStatus,
    DataFreshness,
    DataSource,
    EDStatus,
    MumbaiZone,
    OwnershipType,
)
from app.models.hospital import Hospital, HospitalReadiness, HospitalReadinessLog
from app.schemas.hospital import HospitalCreate, HospitalReadinessCreate, HospitalReadinessUpdate
from app.services.freshness import compute_data_freshness


def compute_capacity_metrics(
    hospital: Hospital,
    available_icu: int,
    available_ed: int,
    incoming_patients: int,
) -> tuple[float, float]:
    """Compute current occupancy percentage and predicted occupancy at arrival."""
    total_beds = hospital.total_icu_beds + hospital.total_emergency_beds
    if total_beds <= 0:
        return 0.0, 0.0
    occupied = max(0, total_beds - (available_icu + available_ed))
    current_pct = round((occupied / total_beds) * 100.0, 2)
    predicted_occupied = occupied + max(0, incoming_patients)
    predicted_pct = round(min(200.0, (predicted_occupied / total_beds) * 100.0), 2)
    return current_pct, predicted_pct


def refresh_readiness_freshness(readiness: HospitalReadiness | None) -> HospitalReadiness | None:
    """Keep data_freshness synchronized and ensure STALE data is never CONFIRMED."""
    if readiness is not None:
        readiness.data_freshness = compute_data_freshness(readiness.last_updated_at)
        if (
            readiness.data_freshness == DataFreshness.STALE
            and readiness.confirmation_status == ConfirmationStatus.CONFIRMED
        ):
            readiness.confirmation_status = ConfirmationStatus.UNCONFIRMED
    return readiness


def create_readiness_log(
    db: Session,
    readiness: HospitalReadiness,
    change_reason: str,
    recorded_at: datetime | None = None,
) -> HospitalReadinessLog:
    """Persist an immutable historical snapshot of hospital readiness."""
    log = HospitalReadinessLog(
        hospital_id=readiness.hospital_id,
        available_icu_beds=readiness.available_icu_beds,
        available_emergency_beds=readiness.available_emergency_beds,
        available_ventilators=readiness.available_ventilators,
        oxygen_available=readiness.oxygen_available,
        available_operation_theatres=readiness.available_operation_theatres,
        ct_available=readiness.ct_available,
        mri_available=readiness.mri_available,
        xray_available=readiness.xray_available,
        blood_bank_available=readiness.blood_bank_available,
        blood_groups_available=dict(readiness.blood_groups_available),
        specialists_on_duty=dict(readiness.specialists_on_duty),
        on_duty_doctors=readiness.on_duty_doctors,
        emergency_team_ready=readiness.emergency_team_ready,
        trauma_team_ready=readiness.trauma_team_ready,
        specialist_response_time_mins=readiness.specialist_response_time_mins,
        current_capacity_pct=readiness.current_capacity_pct,
        incoming_patients=readiness.incoming_patients,
        predicted_capacity_at_arrival_pct=readiness.predicted_capacity_at_arrival_pct,
        data_source=readiness.data_source,
        data_freshness=readiness.data_freshness,
        confirmation_status=readiness.confirmation_status,
        change_reason=change_reason,
        recorded_at=recorded_at or datetime.now(timezone.utc),
    )
    db.add(log)
    return log


def create_hospital(db: Session, payload: HospitalCreate) -> Hospital:
    """Create a static hospital record, its initial readiness, and an initial log."""
    existing = db.scalar(select(Hospital).where(Hospital.hospital_code == payload.hospital_code))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Hospital with code '{payload.hospital_code}' already exists.",
        )

    hospital_data = payload.model_dump(exclude={"initial_readiness"})
    hospital = Hospital(**hospital_data)
    db.add(hospital)
    db.flush()

    init_r = payload.initial_readiness or HospitalReadinessCreate()
    now = init_r.last_updated_at or datetime.now(timezone.utc)
    freshness = compute_data_freshness(now)
    confirmation_status = init_r.confirmation_status
    if freshness == DataFreshness.STALE and confirmation_status == ConfirmationStatus.CONFIRMED:
        confirmation_status = ConfirmationStatus.UNCONFIRMED

    current_pct, predicted_pct = compute_capacity_metrics(
        hospital,
        init_r.available_icu_beds,
        init_r.available_emergency_beds,
        init_r.incoming_patients,
    )

    readiness = HospitalReadiness(
        hospital_id=hospital.id,
        available_icu_beds=init_r.available_icu_beds,
        available_emergency_beds=init_r.available_emergency_beds,
        available_ventilators=init_r.available_ventilators,
        oxygen_available=init_r.oxygen_available,
        available_operation_theatres=init_r.available_operation_theatres,
        ct_available=init_r.ct_available,
        mri_available=init_r.mri_available,
        xray_available=init_r.xray_available,
        blood_bank_available=init_r.blood_bank_available,
        blood_groups_available=dict(init_r.blood_groups_available),
        specialists_on_duty=dict(init_r.specialists_on_duty),
        on_duty_doctors=init_r.on_duty_doctors,
        emergency_team_ready=init_r.emergency_team_ready,
        trauma_team_ready=init_r.trauma_team_ready,
        specialist_response_time_mins=init_r.specialist_response_time_mins,
        current_capacity_pct=current_pct,
        incoming_patients=init_r.incoming_patients,
        predicted_capacity_at_arrival_pct=predicted_pct,
        last_updated_at=now,
        data_source=init_r.data_source,
        data_freshness=freshness,
        confirmation_status=confirmation_status,
    )
    db.add(readiness)
    db.flush()
    create_readiness_log(db, readiness, change_reason="INITIAL_CREATE", recorded_at=now)
    db.commit()
    db.refresh(hospital)
    return hospital


def list_hospitals(
    db: Session,
    *,
    zone: MumbaiZone | None = None,
    ownership_type: OwnershipType | None = None,
    ed_status: EDStatus | None = None,
    data_source: DataSource | None = None,
    data_freshness: DataFreshness | None = None,
    limit: int = 100,
    offset: int = 0,
) -> tuple[int, list[Hospital]]:
    stmt = select(Hospital).options(selectinload(Hospital.readiness))
    if zone is not None:
        stmt = stmt.where(Hospital.zone == zone)
    if ownership_type is not None:
        stmt = stmt.where(Hospital.ownership_type == ownership_type)
    if ed_status is not None:
        stmt = stmt.where(Hospital.ed_status == ed_status)

    hospitals = list(db.scalars(stmt.order_by(Hospital.hospital_code)).all())
    for h in hospitals:
        refresh_readiness_freshness(h.readiness)

    if data_source is not None:
        hospitals = [h for h in hospitals if h.readiness and h.readiness.data_source == data_source]
    if data_freshness is not None:
        hospitals = [
            h for h in hospitals if h.readiness and h.readiness.data_freshness == data_freshness
        ]

    total = len(hospitals)
    return total, hospitals[offset : offset + limit]


def search_hospitals(
    db: Session,
    *,
    q: str | None = None,
    zone: MumbaiZone | None = None,
    has_cardiology: bool | None = None,
    has_neurology: bool | None = None,
    has_neurosurgery: bool | None = None,
    has_trauma_care: bool | None = None,
    has_obstetrics: bool | None = None,
    has_paediatrics: bool | None = None,
    has_stroke_care: bool | None = None,
    has_cardiac_emergency_care: bool | None = None,
    min_icu_beds: int | None = None,
    min_emergency_beds: int | None = None,
    ct_available: bool | None = None,
    mri_available: bool | None = None,
    blood_bank_available: bool | None = None,
    blood_group: str | None = None,
    data_freshness: DataFreshness | None = None,
) -> list[Hospital]:
    stmt = select(Hospital).options(selectinload(Hospital.readiness))
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Hospital.name.ilike(pattern),
                Hospital.address.ilike(pattern),
                Hospital.hospital_code.ilike(pattern),
            )
        )
    if zone is not None:
        stmt = stmt.where(Hospital.zone == zone)

    capability_filters = {
        "has_cardiology": has_cardiology,
        "has_neurology": has_neurology,
        "has_neurosurgery": has_neurosurgery,
        "has_trauma_care": has_trauma_care,
        "has_obstetrics": has_obstetrics,
        "has_paediatrics": has_paediatrics,
        "has_stroke_care": has_stroke_care,
        "has_cardiac_emergency_care": has_cardiac_emergency_care,
    }
    for attr, expected in capability_filters.items():
        if expected is not None:
            stmt = stmt.where(getattr(Hospital, attr) == expected)

    hospitals = list(db.scalars(stmt.order_by(Hospital.hospital_code)).all())
    results: list[Hospital] = []
    for h in hospitals:
        r = refresh_readiness_freshness(h.readiness)
        if r is None:
            continue
        if min_icu_beds is not None and r.available_icu_beds < min_icu_beds:
            continue
        if min_emergency_beds is not None and r.available_emergency_beds < min_emergency_beds:
            continue
        if ct_available is not None and r.ct_available != ct_available:
            continue
        if mri_available is not None and r.mri_available != mri_available:
            continue
        if blood_bank_available is not None and r.blood_bank_available != blood_bank_available:
            continue
        if blood_group is not None and not r.blood_groups_available.get(blood_group, False):
            continue
        if data_freshness is not None and r.data_freshness != data_freshness:
            continue
        results.append(h)

    return results


def get_hospital_or_404(db: Session, hospital_id: UUID) -> Hospital:
    hospital = db.scalar(
        select(Hospital)
        .options(selectinload(Hospital.readiness))
        .where(Hospital.id == hospital_id)
    )
    if hospital is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Hospital '{hospital_id}' not found.",
        )
    refresh_readiness_freshness(hospital.readiness)
    return hospital


def get_readiness_or_404(db: Session, hospital_id: UUID) -> HospitalReadiness:
    hospital = get_hospital_or_404(db, hospital_id)
    if hospital.readiness is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Readiness record for hospital '{hospital_id}' not found.",
        )
    return hospital.readiness


def update_hospital_readiness(
    db: Session, hospital_id: UUID, payload: HospitalReadinessUpdate
) -> HospitalReadiness:
    hospital = get_hospital_or_404(db, hospital_id)
    readiness = hospital.readiness
    if readiness is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Readiness record for hospital '{hospital_id}' not found.",
        )

    new_icu = (
        payload.available_icu_beds
        if payload.available_icu_beds is not None
        else readiness.available_icu_beds
    )
    new_ed = (
        payload.available_emergency_beds
        if payload.available_emergency_beds is not None
        else readiness.available_emergency_beds
    )
    new_vent = (
        payload.available_ventilators
        if payload.available_ventilators is not None
        else readiness.available_ventilators
    )
    new_ot = (
        payload.available_operation_theatres
        if payload.available_operation_theatres is not None
        else readiness.available_operation_theatres
    )

    if new_icu > hospital.total_icu_beds:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"available_icu_beds ({new_icu}) cannot exceed "
                f"total_icu_beds ({hospital.total_icu_beds})."
            ),
        )
    if new_ed > hospital.total_emergency_beds:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"available_emergency_beds ({new_ed}) cannot exceed "
                f"total_emergency_beds ({hospital.total_emergency_beds})."
            ),
        )
    if new_vent > hospital.total_ventilators:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"available_ventilators ({new_vent}) cannot exceed "
                f"total_ventilators ({hospital.total_ventilators})."
            ),
        )
    if new_ot > hospital.total_operation_theatres:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"available_operation_theatres ({new_ot}) cannot exceed "
                f"total_operation_theatres ({hospital.total_operation_theatres})."
            ),
        )

    updatable_fields = (
        "available_icu_beds",
        "available_emergency_beds",
        "available_ventilators",
        "oxygen_available",
        "available_operation_theatres",
        "ct_available",
        "mri_available",
        "xray_available",
        "blood_bank_available",
        "blood_groups_available",
        "specialists_on_duty",
        "on_duty_doctors",
        "emergency_team_ready",
        "trauma_team_ready",
        "specialist_response_time_mins",
        "incoming_patients",
        "confirmation_status",
    )
    for field in updatable_fields:
        val = getattr(payload, field)
        if val is not None:
            setattr(readiness, field, val)

    if payload.ed_status is not None:
        hospital.ed_status = payload.ed_status

    computed_current, computed_predicted = compute_capacity_metrics(
        hospital,
        readiness.available_icu_beds,
        readiness.available_emergency_beds,
        readiness.incoming_patients,
    )
    readiness.current_capacity_pct = (
        payload.current_capacity_pct
        if payload.current_capacity_pct is not None
        else computed_current
    )
    readiness.predicted_capacity_at_arrival_pct = (
        payload.predicted_capacity_at_arrival_pct
        if payload.predicted_capacity_at_arrival_pct is not None
        else computed_predicted
    )

    now = datetime.now(timezone.utc)
    readiness.last_updated_at = now
    readiness.data_source = payload.data_source
    readiness.data_freshness = compute_data_freshness(now, now=now)

    create_readiness_log(
        db, readiness, change_reason=payload.change_reason, recorded_at=now
    )
    db.commit()
    db.refresh(readiness)
    return readiness


def get_hospital_history(
    db: Session, hospital_id: UUID, limit: int = 50, offset: int = 0
) -> list[HospitalReadinessLog]:
    get_hospital_or_404(db, hospital_id)
    stmt = (
        select(HospitalReadinessLog)
        .where(HospitalReadinessLog.hospital_id == hospital_id)
        .order_by(HospitalReadinessLog.recorded_at.desc())
        .offset(offset)
        .limit(limit)
    )
    return list(db.scalars(stmt).all())
