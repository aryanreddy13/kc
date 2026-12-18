"""Hard clinical eligibility filter (Step 1 of FCAW matching).

Evaluates mandatory patient requirements against hospital static capabilities
and dynamic readiness. Missing or stale readiness data is never treated as
available.
"""

from dataclasses import dataclass
from enum import Enum

from app.models.enums import ConfirmationStatus, DataFreshness, EDStatus
from app.models.hospital import Hospital, HospitalReadiness
from app.models.patient import PatientEmergencyProfile
from app.models.patient_enums import BloodGroup, VerificationStatus


class RequirementAvailability(str, Enum):
    AVAILABLE = "AVAILABLE"
    UNAVAILABLE = "UNAVAILABLE"
    UNKNOWN = "UNKNOWN"
    STALE = "STALE"


class EligibilityStatus(str, Enum):
    ELIGIBLE = "ELIGIBLE"
    INELIGIBLE = "INELIGIBLE"
    UNVERIFIED = "UNVERIFIED"


@dataclass
class RequirementCheck:
    category: str  # departments, specialists, equipment, infrastructure, diagnostics, blood_bank
    name: str
    status: RequirementAvailability
    reason: str


@dataclass
class EligibilityResult:
    status: EligibilityStatus
    checks: list[RequirementCheck]
    matched_mandatory: list[str]
    unavailable_mandatory: list[str]
    unknown_or_stale_mandatory: list[str]
    summary_reason: str


# Standard ED baseline items covered by an OPEN General Emergency Department
_BASELINE_ED_ITEMS = {
    "Cardiac Monitor",
    "Defibrillator",
    "ECG",
    "Pulse Oximeter",
    "Nebulizer",
    "Airway Management Kit",
    "Immobilization Equipment",
    "Fetal Monitor",
    "Pediatric Airway Kit",
    "Fluid Resuscitation Supplies",
    "IV Infusion Pump",
    "Vital Signs Monitor",
    "Blood Culture / Lab Panel",
}


def _dynamic_status(
    readiness: HospitalReadiness | None,
    is_available: bool | None,
    item_label: str,
) -> tuple[RequirementAvailability, str]:
    if readiness is None:
        return RequirementAvailability.UNKNOWN, f"{item_label}: no readiness record."
    if readiness.data_freshness == DataFreshness.STALE:
        return RequirementAvailability.STALE, f"{item_label}: readiness data is STALE."
    if is_available is None:
        return RequirementAvailability.UNKNOWN, f"{item_label}: availability unknown."
    if not is_available:
        return RequirementAvailability.UNAVAILABLE, f"{item_label}: confirmed unavailable."
    if readiness.confirmation_status == ConfirmationStatus.DIVERTING:
        return RequirementAvailability.UNAVAILABLE, f"{item_label}: hospital is DIVERTING."
    if readiness.confirmation_status == ConfirmationStatus.UNCONFIRMED:
        return (
            RequirementAvailability.UNKNOWN,
            f"{item_label}: readiness is UNCONFIRMED.",
        )
    return RequirementAvailability.AVAILABLE, f"{item_label}: confirmed available."


def check_requirement(
    hospital: Hospital,
    readiness: HospitalReadiness | None,
    category: str,
    name: str,
) -> RequirementCheck:
    """Evaluate a single requirement against hospital static + readiness data."""
    if category == "departments":
        dept_map = {
            "General Emergency": hospital.has_general_emergency,
            "Cardiology": hospital.has_cardiology,
            "Cardiac Emergency Care": hospital.has_cardiac_emergency_care,
            "Neurology": hospital.has_neurology,
            "Neurosurgery": hospital.has_neurosurgery,
            "Trauma Care": hospital.has_trauma_care,
            "Obstetrics": hospital.has_obstetrics,
            "Paediatrics": hospital.has_paediatrics,
            "Stroke Care": hospital.has_stroke_care,
        }
        if name not in dept_map:
            return RequirementCheck(
                category, name, RequirementAvailability.UNKNOWN, f"{name}: untracked department."
            )
        if not dept_map[name]:
            return RequirementCheck(
                category, name, RequirementAvailability.UNAVAILABLE, f"{name}: department not offered."
            )
        if hospital.ed_status == EDStatus.CLOSED:
            return RequirementCheck(
                category, name, RequirementAvailability.UNAVAILABLE, f"{name}: ED is CLOSED."
            )
        return RequirementCheck(
            category, name, RequirementAvailability.AVAILABLE, f"{name}: department available."
        )

    if category == "specialists":
        if readiness is None:
            return RequirementCheck(
                category, name, RequirementAvailability.UNKNOWN, f"{name}: no readiness record."
            )
        if readiness.data_freshness == DataFreshness.STALE:
            return RequirementCheck(
                category, name, RequirementAvailability.STALE, f"{name}: readiness data is STALE."
            )
        if name == "Emergency Physician":
            ok = readiness.emergency_team_ready and readiness.on_duty_doctors > 0
            st, rsn = _dynamic_status(readiness, ok, name)
            return RequirementCheck(category, name, st, rsn)
        if name == "Trauma Team":
            if not hospital.has_trauma_care:
                return RequirementCheck(
                    category, name, RequirementAvailability.UNAVAILABLE, "Trauma care not offered."
                )
            st, rsn = _dynamic_status(readiness, readiness.trauma_team_ready, name)
            return RequirementCheck(category, name, st, rsn)

        spec_key_map = {
            "Cardiologist": "Cardiology",
            "Neurologist": "Neurology",
            "Neurosurgeon": "Neurosurgery",
            "Obstetrician": "Obstetrics",
            "Paediatrician": "Paediatrics",
            "Trauma Surgeon": "Trauma",
            "Orthopaedic Surgeon": "Orthopaedics",
        }
        dept_key = spec_key_map.get(name, name)
        if dept_key not in readiness.specialists_on_duty:
            return RequirementCheck(
                category,
                name,
                RequirementAvailability.UNKNOWN,
                f"{name}: specialist count not reported.",
            )
        count = readiness.specialists_on_duty[dept_key]
        st, rsn = _dynamic_status(readiness, count > 0, name)
        return RequirementCheck(category, name, st, rsn)

    # equipment / infrastructure / diagnostics
    if name == "Emergency Bed":
        if hospital.ed_status == EDStatus.CLOSED or hospital.total_emergency_beds == 0:
            return RequirementCheck(
                category, name, RequirementAvailability.UNAVAILABLE, "Emergency beds unavailable."
            )
        ok = readiness.available_emergency_beds > 0 if readiness else None
        st, rsn = _dynamic_status(readiness, ok, name)
        return RequirementCheck(category, name, st, rsn)

    if name == "ICU Bed":
        if hospital.total_icu_beds == 0:
            return RequirementCheck(
                category, name, RequirementAvailability.UNAVAILABLE, "Hospital has 0 ICU beds."
            )
        ok = readiness.available_icu_beds > 0 if readiness else None
        st, rsn = _dynamic_status(readiness, ok, name)
        return RequirementCheck(category, name, st, rsn)

    if name == "Operation Theatre":
        if hospital.total_operation_theatres == 0:
            return RequirementCheck(
                category, name, RequirementAvailability.UNAVAILABLE, "No operation theatres."
            )
        ok = readiness.available_operation_theatres > 0 if readiness else None
        st, rsn = _dynamic_status(readiness, ok, name)
        return RequirementCheck(category, name, st, rsn)

    if name == "Ventilator":
        if hospital.total_ventilators == 0:
            return RequirementCheck(
                category, name, RequirementAvailability.UNAVAILABLE, "No ventilators."
            )
        ok = readiness.available_ventilators > 0 if readiness else None
        st, rsn = _dynamic_status(readiness, ok, name)
        return RequirementCheck(category, name, st, rsn)

    if name == "Oxygen Supply":
        if not hospital.has_oxygen_supply:
            return RequirementCheck(
                category, name, RequirementAvailability.UNAVAILABLE, "No oxygen supply."
            )
        ok = readiness.oxygen_available if readiness else None
        st, rsn = _dynamic_status(readiness, ok, name)
        return RequirementCheck(category, name, st, rsn)

    if name == "CT Scan":
        if not hospital.has_ct_scan:
            return RequirementCheck(
                category, name, RequirementAvailability.UNAVAILABLE, "No CT scan."
            )
        ok = readiness.ct_available if readiness else None
        st, rsn = _dynamic_status(readiness, ok, name)
        return RequirementCheck(category, name, st, rsn)

    if name == "MRI":
        if not hospital.has_mri:
            return RequirementCheck(
                category, name, RequirementAvailability.UNAVAILABLE, "No MRI."
            )
        ok = readiness.mri_available if readiness else None
        st, rsn = _dynamic_status(readiness, ok, name)
        return RequirementCheck(category, name, st, rsn)

    if name == "X-Ray":
        if not hospital.has_xray:
            return RequirementCheck(
                category, name, RequirementAvailability.UNAVAILABLE, "No X-Ray."
            )
        ok = readiness.xray_available if readiness else None
        st, rsn = _dynamic_status(readiness, ok, name)
        return RequirementCheck(category, name, st, rsn)

    if name == "Blood Bank":
        if not hospital.has_blood_bank:
            return RequirementCheck(
                category, name, RequirementAvailability.UNAVAILABLE, "No blood bank."
            )
        ok = readiness.blood_bank_available if readiness else None
        st, rsn = _dynamic_status(readiness, ok, name)
        return RequirementCheck(category, name, st, rsn)

    if name in _BASELINE_ED_ITEMS:
        if not hospital.has_general_emergency or hospital.ed_status == EDStatus.CLOSED:
            return RequirementCheck(
                category, name, RequirementAvailability.UNAVAILABLE, f"{name}: ED closed/unavailable."
            )
        st, rsn = _dynamic_status(readiness, True, name)
        return RequirementCheck(category, name, st, rsn)

    return RequirementCheck(
        category,
        name,
        RequirementAvailability.UNKNOWN,
        f"{name}: capability not tracked in hospital readiness schema.",
    )


def evaluate_hospital_eligibility(
    hospital: Hospital,
    readiness: HospitalReadiness | None,
    patient: PatientEmergencyProfile,
) -> EligibilityResult:
    """Apply the hard clinical eligibility filter for one hospital and one patient."""
    checks: list[RequirementCheck] = []
    mandatory = patient.mandatory_requirements or {}

    for tier_key in ("departments", "specialists", "equipment", "infrastructure", "diagnostics"):
        for item_name in mandatory.get(tier_key, []):
            checks.append(check_requirement(hospital, readiness, tier_key, item_name))

    if patient.requires_blood_bank:
        bb_check = check_requirement(hospital, readiness, "infrastructure", "Blood Bank")
        checks.append(bb_check)
        if (
            bb_check.status == RequirementAvailability.AVAILABLE
            and patient.required_blood_group != BloodGroup.UNKNOWN
            and patient.blood_group_verification_status == VerificationStatus.CONFIRMED
            and readiness is not None
        ):
            bg_key = patient.required_blood_group.value
            if bg_key not in readiness.blood_groups_available:
                checks.append(
                    RequirementCheck(
                        "blood_bank",
                        f"Blood Group {bg_key}",
                        RequirementAvailability.UNKNOWN,
                        f"Blood group {bg_key} availability not reported.",
                    )
                )
            elif not readiness.blood_groups_available[bg_key]:
                checks.append(
                    RequirementCheck(
                        "blood_bank",
                        f"Blood Group {bg_key}",
                        RequirementAvailability.UNAVAILABLE,
                        f"Blood group {bg_key} unavailable.",
                    )
                )
            else:
                checks.append(
                    RequirementCheck(
                        "blood_bank",
                        f"Blood Group {bg_key}",
                        RequirementAvailability.AVAILABLE,
                        f"Blood group {bg_key} available.",
                    )
                )

    matched = [c.name for c in checks if c.status == RequirementAvailability.AVAILABLE]
    unavailable = [c.name for c in checks if c.status == RequirementAvailability.UNAVAILABLE]
    unknown_or_stale = [
        c.name
        for c in checks
        if c.status in (RequirementAvailability.UNKNOWN, RequirementAvailability.STALE)
    ]

    if unavailable:
        status = EligibilityStatus.INELIGIBLE
        reason = f"Ineligible: missing mandatory requirement(s): {', '.join(unavailable)}."
    elif unknown_or_stale:
        status = EligibilityStatus.UNVERIFIED
        reason = (
            f"Unverified: mandatory requirement(s) unknown or stale: "
            f"{', '.join(unknown_or_stale)}."
        )
    else:
        status = EligibilityStatus.ELIGIBLE
        reason = "Eligible: all mandatory clinical requirements are confirmed available."

    return EligibilityResult(
        status=status,
        checks=checks,
        matched_mandatory=matched,
        unavailable_mandatory=unavailable,
        unknown_or_stale_mandatory=unknown_or_stale,
        summary_reason=reason,
    )
