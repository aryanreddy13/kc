from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import AuthenticatedUser, UserRole, require_roles
from app.services.alert_service import enforce_hospital_staff_scope
from app.models.enums import DataFreshness, DataSource, EDStatus, MumbaiZone, OwnershipType
from app.schemas.hospital import (
    HospitalCreate,
    HospitalDetailResponse,
    HospitalListResponse,
    HospitalReadinessLogResponse,
    HospitalReadinessResponse,
    HospitalReadinessUpdate,
    HospitalSummaryResponse,
)
from app.services import hospital_service

router = APIRouter(prefix="/hospitals", tags=["Hospitals & Readiness"])


@router.get("", response_model=HospitalListResponse, summary="List hospitals with readiness")
def list_hospitals(
    zone: MumbaiZone | None = None,
    ownership_type: OwnershipType | None = None,
    ed_status: EDStatus | None = None,
    data_source: DataSource | None = None,
    data_freshness: DataFreshness | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _=Depends(require_roles(UserRole.DISPATCHER, UserRole.HOSPITAL_STAFF, UserRole.ADMIN)),
) -> HospitalListResponse:
    total, items = hospital_service.list_hospitals(
        db,
        zone=zone,
        ownership_type=ownership_type,
        ed_status=ed_status,
        data_source=data_source,
        data_freshness=data_freshness,
        limit=limit,
        offset=offset,
    )
    return HospitalListResponse(
        total=total,
        items=[HospitalSummaryResponse.model_validate(h) for h in items],
    )


@router.post(
    "",
    response_model=HospitalDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a hospital with initial readiness",
)
def create_hospital(
    payload: HospitalCreate,
    db: Session = Depends(get_db),
    _=Depends(require_roles(UserRole.ADMIN)),
) -> HospitalDetailResponse:
    hospital = hospital_service.create_hospital(db, payload)
    return HospitalDetailResponse.model_validate(hospital)


@router.get(
    "/search",
    response_model=list[HospitalSummaryResponse],
    summary="Search hospitals by clinical capability, infrastructure, and readiness",
)
def search_hospitals(
    q: str | None = Query(default=None, description="Search by name, code, or address"),
    zone: MumbaiZone | None = None,
    has_cardiology: bool | None = None,
    has_neurology: bool | None = None,
    has_neurosurgery: bool | None = None,
    has_trauma_care: bool | None = None,
    has_obstetrics: bool | None = None,
    has_paediatrics: bool | None = None,
    has_stroke_care: bool | None = None,
    has_cardiac_emergency_care: bool | None = None,
    min_icu_beds: int | None = Query(default=None, ge=0),
    min_emergency_beds: int | None = Query(default=None, ge=0),
    ct_available: bool | None = None,
    mri_available: bool | None = None,
    blood_bank_available: bool | None = None,
    blood_group: str | None = None,
    data_freshness: DataFreshness | None = None,
    db: Session = Depends(get_db),
    _=Depends(require_roles(UserRole.DISPATCHER, UserRole.HOSPITAL_STAFF, UserRole.ADMIN)),
) -> list[HospitalSummaryResponse]:
    hospitals = hospital_service.search_hospitals(
        db,
        q=q,
        zone=zone,
        has_cardiology=has_cardiology,
        has_neurology=has_neurology,
        has_neurosurgery=has_neurosurgery,
        has_trauma_care=has_trauma_care,
        has_obstetrics=has_obstetrics,
        has_paediatrics=has_paediatrics,
        has_stroke_care=has_stroke_care,
        has_cardiac_emergency_care=has_cardiac_emergency_care,
        min_icu_beds=min_icu_beds,
        min_emergency_beds=min_emergency_beds,
        ct_available=ct_available,
        mri_available=mri_available,
        blood_bank_available=blood_bank_available,
        blood_group=blood_group,
        data_freshness=data_freshness,
    )
    return [HospitalSummaryResponse.model_validate(h) for h in hospitals]


@router.get(
    "/{hospital_id}",
    response_model=HospitalDetailResponse,
    summary="Get full hospital details and current readiness",
)
def get_hospital(
    hospital_id: UUID,
    db: Session = Depends(get_db),
    _=Depends(
        require_roles(
            UserRole.DISPATCHER,
            UserRole.HOSPITAL_STAFF,
            UserRole.AMBULANCE_CREW,
            UserRole.ADMIN,
        )
    ),
) -> HospitalDetailResponse:
    hospital = hospital_service.get_hospital_or_404(db, hospital_id)
    return HospitalDetailResponse.model_validate(hospital)


@router.get(
    "/{hospital_id}/readiness",
    response_model=HospitalReadinessResponse,
    summary="Get current dynamic readiness for a hospital",
)
def get_hospital_readiness(
    hospital_id: UUID,
    db: Session = Depends(get_db),
    _=Depends(require_roles(UserRole.DISPATCHER, UserRole.HOSPITAL_STAFF, UserRole.ADMIN)),
) -> HospitalReadinessResponse:
    readiness = hospital_service.get_readiness_or_404(db, hospital_id)
    return HospitalReadinessResponse.model_validate(readiness)


@router.patch(
    "/{hospital_id}/readiness",
    response_model=HospitalReadinessResponse,
    summary="Update dynamic readiness and record a historical log",
)
def patch_hospital_readiness(
    hospital_id: UUID,
    payload: HospitalReadinessUpdate,
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(
        require_roles(UserRole.HOSPITAL_STAFF, UserRole.ADMIN)
    ),
) -> HospitalReadinessResponse:
    enforce_hospital_staff_scope(user, hospital_id)
    readiness = hospital_service.update_hospital_readiness(db, hospital_id, payload)
    return HospitalReadinessResponse.model_validate(readiness)


@router.get(
    "/{hospital_id}/history",
    response_model=list[HospitalReadinessLogResponse],
    summary="Get historical readiness logs for a hospital",
)
def get_hospital_history(
    hospital_id: UUID,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _=Depends(require_roles(UserRole.DISPATCHER, UserRole.HOSPITAL_STAFF, UserRole.ADMIN)),
) -> list[HospitalReadinessLogResponse]:
    logs = hospital_service.get_hospital_history(db, hospital_id, limit=limit, offset=offset)
    return [HospitalReadinessLogResponse.model_validate(entry) for entry in logs]
