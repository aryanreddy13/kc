from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import UserRole, require_roles
from app.models.patient_enums import EmergencyCategory, EmergencySeverity, VerificationStatus
from app.schemas.patient import (
    CategoryRequirementsResponse,
    EmergencyCategoryInfoResponse,
    PatientEmergencyProfileCreate,
    PatientEmergencyProfileResponse,
    PatientEmergencyProfileUpdate,
    PatientProfileListResponse,
)
from app.services import patient_service
from app.services.clinical_mapping import (
    CLINICAL_CATEGORY_MAPPINGS,
    CLINICAL_MAPPING_DISCLAIMER,
    get_category_mapping,
)

router = APIRouter(
    prefix="/patients",
    tags=["Patient Emergency Profiling"],
    dependencies=[Depends(require_roles(UserRole.DISPATCHER, UserRole.ADMIN))],
)


@router.post(
    "/profiles",
    response_model=PatientEmergencyProfileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a structured patient emergency profile",
)
def create_patient_profile(
    payload: PatientEmergencyProfileCreate,
    db: Session = Depends(get_db),
) -> PatientEmergencyProfileResponse:
    profile = patient_service.create_patient_profile(db, payload)
    return PatientEmergencyProfileResponse.model_validate(profile)


@router.get(
    "/profiles",
    response_model=PatientProfileListResponse,
    summary="List patient emergency profiles",
)
def list_patient_profiles(
    emergency_category: EmergencyCategory | None = None,
    severity: EmergencySeverity | None = None,
    verification_status: VerificationStatus | None = None,
    is_simulated: bool | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PatientProfileListResponse:
    total, items = patient_service.list_patient_profiles(
        db,
        emergency_category=emergency_category,
        severity=severity,
        verification_status=verification_status,
        is_simulated=is_simulated,
        limit=limit,
        offset=offset,
    )
    return PatientProfileListResponse(
        total=total,
        items=[PatientEmergencyProfileResponse.model_validate(p) for p in items],
    )


@router.get(
    "/profiles/{profile_id}",
    response_model=PatientEmergencyProfileResponse,
    summary="Retrieve a patient emergency profile by ID",
)
def get_patient_profile(
    profile_id: UUID,
    db: Session = Depends(get_db),
) -> PatientEmergencyProfileResponse:
    profile = patient_service.get_patient_profile_or_404(db, profile_id)
    return PatientEmergencyProfileResponse.model_validate(profile)


@router.patch(
    "/profiles/{profile_id}",
    response_model=PatientEmergencyProfileResponse,
    summary="Update a patient emergency profile",
)
def patch_patient_profile(
    profile_id: UUID,
    payload: PatientEmergencyProfileUpdate,
    db: Session = Depends(get_db),
) -> PatientEmergencyProfileResponse:
    profile = patient_service.update_patient_profile(db, profile_id, payload)
    return PatientEmergencyProfileResponse.model_validate(profile)


@router.get(
    "/emergency-categories",
    response_model=list[EmergencyCategoryInfoResponse],
    summary="List supported emergency categories",
)
def list_emergency_categories() -> list[EmergencyCategoryInfoResponse]:
    return [
        EmergencyCategoryInfoResponse(
            category=m.category,
            display_name=m.display_name,
            description=m.description,
            blood_bank_potentially_required=m.blood_bank_potentially_required,
            disclaimer=CLINICAL_MAPPING_DISCLAIMER,
        )
        for m in CLINICAL_CATEGORY_MAPPINGS.values()
    ]


@router.get(
    "/emergency-categories/{category}/requirements",
    response_model=CategoryRequirementsResponse,
    summary="Get prototype mandatory and recommended clinical requirements for a category",
)
def get_category_requirements(
    category: EmergencyCategory,
) -> CategoryRequirementsResponse:
    mapping = get_category_mapping(category)
    return CategoryRequirementsResponse(
        category=mapping.category,
        display_name=mapping.display_name,
        description=mapping.description,
        mandatory=mapping.mandatory.to_dict(),
        recommended=mapping.recommended.to_dict(),
        blood_bank_potentially_required=mapping.blood_bank_potentially_required,
        disclaimer=CLINICAL_MAPPING_DISCLAIMER,
    )
