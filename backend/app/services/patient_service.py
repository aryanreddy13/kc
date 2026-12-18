from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.patient import PatientEmergencyProfile
from app.models.patient_enums import EmergencyCategory, EmergencySeverity, VerificationStatus
from app.schemas.patient import (
    PatientEmergencyProfileCreate,
    PatientEmergencyProfileUpdate,
    evaluate_clinical_warnings_and_downgrades,
)
from app.services.clinical_mapping import resolve_patient_requirements


def create_patient_profile(
    db: Session, payload: PatientEmergencyProfileCreate
) -> PatientEmergencyProfile:
    """Create and persist a structured patient emergency profile."""
    existing = db.scalar(
        select(PatientEmergencyProfile).where(
            PatientEmergencyProfile.profile_code == payload.profile_code
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Patient profile with code '{payload.profile_code}' already exists.",
        )

    overrides_dict = payload.patient_overrides.model_dump()
    resolved = resolve_patient_requirements(
        payload.emergency_category,
        patient_overrides=overrides_dict,
        requires_blood_bank_override=payload.requires_blood_bank,
    )

    profile = PatientEmergencyProfile(
        profile_code=payload.profile_code,
        emergency_category=payload.emergency_category,
        age_years=payload.age_years,
        age_category=payload.age_category,
        chief_complaint=payload.chief_complaint,
        symptoms=list(payload.symptoms),
        severity=payload.severity,
        consciousness_status=payload.consciousness_status,
        breathing_status=payload.breathing_status,
        pregnancy_status=payload.pregnancy_status,
        known_allergies=list(payload.known_allergies),
        allergies_verification_status=payload.allergies_verification_status,
        relevant_medical_history=list(payload.relevant_medical_history),
        medical_history_verification_status=payload.medical_history_verification_status,
        suspected_clinical_requirements=list(payload.suspected_clinical_requirements),
        mandatory_requirements=resolved["mandatory_requirements"],
        recommended_requirements=resolved["recommended_requirements"],
        required_specialists=resolved["required_specialists"],
        required_departments=resolved["required_departments"],
        required_equipment_infrastructure=resolved["required_equipment_infrastructure"],
        patient_overrides=overrides_dict,
        requires_blood_bank=resolved["requires_blood_bank"],
        required_blood_group=payload.required_blood_group,
        blood_group_verification_status=payload.blood_group_verification_status,
        additional_clinical_notes=payload.additional_clinical_notes,
        validation_warnings=list(payload.validation_warnings),
        data_source=payload.data_source,
        verification_status=payload.verification_status,
        is_simulated=payload.is_simulated,
        simulation_disclaimer=payload.simulation_disclaimer,
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


def list_patient_profiles(
    db: Session,
    *,
    emergency_category: EmergencyCategory | None = None,
    severity: EmergencySeverity | None = None,
    verification_status: VerificationStatus | None = None,
    is_simulated: bool | None = None,
    limit: int = 100,
    offset: int = 0,
) -> tuple[int, list[PatientEmergencyProfile]]:
    stmt = select(PatientEmergencyProfile)
    if emergency_category is not None:
        stmt = stmt.where(PatientEmergencyProfile.emergency_category == emergency_category)
    if severity is not None:
        stmt = stmt.where(PatientEmergencyProfile.severity == severity)
    if verification_status is not None:
        stmt = stmt.where(PatientEmergencyProfile.verification_status == verification_status)
    if is_simulated is not None:
        stmt = stmt.where(PatientEmergencyProfile.is_simulated == is_simulated)

    all_rows = list(db.scalars(stmt.order_by(PatientEmergencyProfile.created_at.desc())).all())
    return len(all_rows), all_rows[offset : offset + limit]


def get_patient_profile_or_404(
    db: Session, profile_id: UUID
) -> PatientEmergencyProfile:
    profile = db.scalar(
        select(PatientEmergencyProfile).where(PatientEmergencyProfile.id == profile_id)
    )
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Patient emergency profile '{profile_id}' not found.",
        )
    return profile


def update_patient_profile(
    db: Session, profile_id: UUID, payload: PatientEmergencyProfileUpdate
) -> PatientEmergencyProfile:
    profile = get_patient_profile_or_404(db, profile_id)

    new_category = payload.emergency_category or profile.emergency_category
    new_age_years = payload.age_years if payload.age_years is not None else profile.age_years
    new_age_cat = payload.age_category or profile.age_category
    new_severity = payload.severity or profile.severity
    new_consciousness = payload.consciousness_status or profile.consciousness_status
    new_breathing = payload.breathing_status or profile.breathing_status
    new_pregnancy = payload.pregnancy_status or profile.pregnancy_status
    new_blood_group = payload.required_blood_group or profile.required_blood_group
    new_blood_verif = (
        payload.blood_group_verification_status or profile.blood_group_verification_status
    )
    new_verif = payload.verification_status or profile.verification_status

    try:
        warnings, eff_verif, eff_blood_verif = evaluate_clinical_warnings_and_downgrades(
            emergency_category=new_category,
            age_years=new_age_years,
            age_category=new_age_cat,
            severity=new_severity,
            consciousness_status=new_consciousness,
            breathing_status=new_breathing,
            pregnancy_status=new_pregnancy,
            required_blood_group=new_blood_group,
            blood_group_verification_status=new_blood_verif,
            verification_status=new_verif,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    simple_fields = (
        "emergency_category",
        "age_years",
        "age_category",
        "chief_complaint",
        "symptoms",
        "severity",
        "consciousness_status",
        "breathing_status",
        "pregnancy_status",
        "known_allergies",
        "allergies_verification_status",
        "relevant_medical_history",
        "medical_history_verification_status",
        "suspected_clinical_requirements",
        "required_blood_group",
        "blood_group_verification_status",
        "additional_clinical_notes",
        "data_source",
        "verification_status",
    )
    for field in simple_fields:
        val = getattr(payload, field)
        if val is not None:
            setattr(profile, field, val)

    profile.validation_warnings = warnings
    profile.verification_status = eff_verif
    profile.blood_group_verification_status = eff_blood_verif

    overrides_dict = (
        payload.patient_overrides.model_dump()
        if payload.patient_overrides is not None
        else dict(profile.patient_overrides)
    )
    profile.patient_overrides = overrides_dict

    blood_bank_override = (
        payload.requires_blood_bank
        if payload.requires_blood_bank is not None
        else profile.requires_blood_bank
    )
    resolved = resolve_patient_requirements(
        profile.emergency_category,
        patient_overrides=overrides_dict,
        requires_blood_bank_override=blood_bank_override,
    )
    profile.mandatory_requirements = resolved["mandatory_requirements"]
    profile.recommended_requirements = resolved["recommended_requirements"]
    profile.required_specialists = resolved["required_specialists"]
    profile.required_departments = resolved["required_departments"]
    profile.required_equipment_infrastructure = resolved["required_equipment_infrastructure"]
    profile.requires_blood_bank = resolved["requires_blood_bank"]

    db.commit()
    db.refresh(profile)
    return profile
