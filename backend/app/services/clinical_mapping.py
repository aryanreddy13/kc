"""Configurable prototype clinical requirement mappings per emergency category.

DISCLAIMER:
These mappings are configurable prototype rules for software demonstration and
system architecture testing only. They do NOT constitute validated clinical
protocols or medical guidance. Qualified clinical experts must review and
validate all capability mappings before any real-world deployment.
"""

from dataclasses import dataclass, field

from app.models.patient_enums import EmergencyCategory

CLINICAL_MAPPING_DISCLAIMER = (
    "PROTOTYPE MAPPING ONLY - NOT VALIDATED MEDICAL GUIDANCE. "
    "Clinical experts must validate all category-to-capability rules before real-world use."
)


@dataclass(frozen=True)
class RequirementTier:
    """Distinguishes mandatory capability requirements from recommended ones."""

    departments: list[str] = field(default_factory=list)
    specialists: list[str] = field(default_factory=list)
    equipment: list[str] = field(default_factory=list)
    infrastructure: list[str] = field(default_factory=list)
    diagnostics: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, list[str]]:
        return {
            "departments": list(self.departments),
            "specialists": list(self.specialists),
            "equipment": list(self.equipment),
            "infrastructure": list(self.infrastructure),
            "diagnostics": list(self.diagnostics),
        }


@dataclass(frozen=True)
class CategoryClinicalMapping:
    """Complete prototype clinical requirement profile for an emergency category."""

    category: EmergencyCategory
    display_name: str
    description: str
    mandatory: RequirementTier
    recommended: RequirementTier
    blood_bank_potentially_required: bool = False
    notes: str = CLINICAL_MAPPING_DISCLAIMER


CLINICAL_CATEGORY_MAPPINGS: dict[EmergencyCategory, CategoryClinicalMapping] = {
    EmergencyCategory.CARDIAC_EMERGENCY: CategoryClinicalMapping(
        category=EmergencyCategory.CARDIAC_EMERGENCY,
        display_name="Cardiac Emergency",
        description="Acute coronary syndromes, arrhythmias, cardiogenic shock, or cardiac arrest.",
        mandatory=RequirementTier(
            departments=["General Emergency", "Cardiac Emergency Care"],
            specialists=["Emergency Physician"],
            equipment=["Cardiac Monitor", "Defibrillator", "Oxygen Supply"],
            infrastructure=["Emergency Bed"],
            diagnostics=["ECG"],
        ),
        recommended=RequirementTier(
            departments=["Cardiology"],
            specialists=["Cardiologist"],
            equipment=["Ventilator", "Infusion Pump"],
            infrastructure=["ICU Bed", "Cath Lab"],
            diagnostics=["Troponin Assay", "Echocardiography", "X-Ray"],
        ),
        blood_bank_potentially_required=False,
    ),
    EmergencyCategory.STROKE: CategoryClinicalMapping(
        category=EmergencyCategory.STROKE,
        display_name="Stroke",
        description="Acute ischemic or hemorrhagic cerebrovascular event requiring rapid neuroimaging.",
        mandatory=RequirementTier(
            departments=["General Emergency", "Stroke Care"],
            specialists=["Emergency Physician"],
            equipment=["Oxygen Supply"],
            infrastructure=["Emergency Bed"],
            diagnostics=["CT Scan"],
        ),
        recommended=RequirementTier(
            departments=["Neurology", "Neurosurgery"],
            specialists=["Neurologist", "Neurosurgeon"],
            equipment=["Ventilator"],
            infrastructure=["ICU Bed", "Stroke Unit"],
            diagnostics=["MRI", "CT Angiography"],
        ),
        blood_bank_potentially_required=False,
    ),
    EmergencyCategory.MAJOR_TRAUMA: CategoryClinicalMapping(
        category=EmergencyCategory.MAJOR_TRAUMA,
        display_name="Major Trauma",
        description="Severe multi-system injury, penetrating trauma, or significant hemorrhage.",
        mandatory=RequirementTier(
            departments=["General Emergency", "Trauma Care"],
            specialists=["Trauma Team"],
            equipment=["Oxygen Supply", "Airway Management Kit"],
            infrastructure=["Emergency Bed", "Operation Theatre"],
            diagnostics=["X-Ray"],
        ),
        recommended=RequirementTier(
            departments=["Neurosurgery"],
            specialists=["Trauma Surgeon", "Orthopaedic Surgeon", "Anesthesiologist"],
            equipment=["Ventilator", "Rapid Infuser"],
            infrastructure=["ICU Bed", "Blood Bank"],
            diagnostics=["CT Scan", "FAST Ultrasound"],
        ),
        blood_bank_potentially_required=True,
    ),
    EmergencyCategory.ROAD_TRAFFIC_ACCIDENT: CategoryClinicalMapping(
        category=EmergencyCategory.ROAD_TRAFFIC_ACCIDENT,
        display_name="Road Traffic Accident",
        description="Motor vehicle, two-wheeler, or pedestrian collision with potential polytrauma.",
        mandatory=RequirementTier(
            departments=["General Emergency", "Trauma Care"],
            specialists=["Emergency Physician"],
            equipment=["Oxygen Supply", "Immobilization Equipment"],
            infrastructure=["Emergency Bed"],
            diagnostics=["X-Ray"],
        ),
        recommended=RequirementTier(
            departments=["Neurosurgery"],
            specialists=["Trauma Surgeon", "Orthopaedic Surgeon"],
            equipment=["Ventilator"],
            infrastructure=["Operation Theatre", "ICU Bed", "Blood Bank"],
            diagnostics=["CT Scan", "FAST Ultrasound"],
        ),
        blood_bank_potentially_required=True,
    ),
    EmergencyCategory.RESPIRATORY_EMERGENCY: CategoryClinicalMapping(
        category=EmergencyCategory.RESPIRATORY_EMERGENCY,
        display_name="Respiratory Emergency",
        description="Acute respiratory distress, severe asthma/COPD exacerbation, or hypoxia.",
        mandatory=RequirementTier(
            departments=["General Emergency"],
            specialists=["Emergency Physician"],
            equipment=["Oxygen Supply", "Pulse Oximeter", "Nebulizer"],
            infrastructure=["Emergency Bed"],
            diagnostics=["X-Ray"],
        ),
        recommended=RequirementTier(
            departments=[],
            specialists=["Pulmonologist", "Intensivist"],
            equipment=["Ventilator", "BiPAP/CPAP"],
            infrastructure=["ICU Bed"],
            diagnostics=["ABG Analyzer", "CT Scan"],
        ),
        blood_bank_potentially_required=False,
    ),
    EmergencyCategory.OBSTETRIC_EMERGENCY: CategoryClinicalMapping(
        category=EmergencyCategory.OBSTETRIC_EMERGENCY,
        display_name="Obstetric Emergency",
        description="Acute pregnancy-related or postpartum emergency (e.g., eclampsia, hemorrhage, obstructed labor).",
        mandatory=RequirementTier(
            departments=["General Emergency", "Obstetrics"],
            specialists=["Obstetrician"],
            equipment=["Oxygen Supply", "Fetal Monitor"],
            infrastructure=["Emergency Bed"],
            diagnostics=[],
        ),
        recommended=RequirementTier(
            departments=["Paediatrics"],
            specialists=["Anesthesiologist", "Neonatologist"],
            equipment=["Neonatal Resuscitation Kit"],
            infrastructure=["Operation Theatre", "Blood Bank", "ICU Bed"],
            diagnostics=["Ultrasound"],
        ),
        blood_bank_potentially_required=True,
    ),
    EmergencyCategory.PEDIATRIC_EMERGENCY: CategoryClinicalMapping(
        category=EmergencyCategory.PEDIATRIC_EMERGENCY,
        display_name="Pediatric Emergency",
        description="Acute life-threatening illness or injury in neonates, infants, children, or adolescents.",
        mandatory=RequirementTier(
            departments=["General Emergency", "Paediatrics"],
            specialists=["Paediatrician"],
            equipment=["Pediatric Airway Kit", "Oxygen Supply"],
            infrastructure=["Emergency Bed"],
            diagnostics=[],
        ),
        recommended=RequirementTier(
            departments=["Trauma Care"],
            specialists=["Pediatric Intensivist"],
            equipment=["Pediatric Ventilator"],
            infrastructure=["PICU / ICU Bed"],
            diagnostics=["X-Ray", "Blood Gas Analyzer"],
        ),
        blood_bank_potentially_required=False,
    ),
    EmergencyCategory.BURNS: CategoryClinicalMapping(
        category=EmergencyCategory.BURNS,
        display_name="Burns",
        description="Thermal, chemical, or electrical burns with airway or fluid-resuscitation risk.",
        mandatory=RequirementTier(
            departments=["General Emergency"],
            specialists=["Emergency Physician"],
            equipment=["Oxygen Supply", "Fluid Resuscitation Supplies"],
            infrastructure=["Emergency Bed"],
            diagnostics=[],
        ),
        recommended=RequirementTier(
            departments=["Trauma Care"],
            specialists=["Burns / Plastic Surgeon", "Intensivist"],
            equipment=["Ventilator"],
            infrastructure=["ICU Bed", "Operation Theatre", "Isolation / Burn Unit"],
            diagnostics=["ABG Analyzer", "X-Ray"],
        ),
        blood_bank_potentially_required=True,
    ),
    EmergencyCategory.SEVERE_INFECTION_SEPSIS: CategoryClinicalMapping(
        category=EmergencyCategory.SEVERE_INFECTION_SEPSIS,
        display_name="Severe Infection / Sepsis",
        description="Suspected sepsis, septic shock, or severe systemic infection.",
        mandatory=RequirementTier(
            departments=["General Emergency"],
            specialists=["Emergency Physician"],
            equipment=["Oxygen Supply", "IV Infusion Pump"],
            infrastructure=["Emergency Bed"],
            diagnostics=["Blood Culture / Lab Panel"],
        ),
        recommended=RequirementTier(
            departments=[],
            specialists=["Intensivist", "Infectious Disease Specialist"],
            equipment=["Ventilator"],
            infrastructure=["ICU Bed"],
            diagnostics=["Lactate Assay", "X-Ray", "CT Scan"],
        ),
        blood_bank_potentially_required=False,
    ),
    EmergencyCategory.GENERAL_MEDICAL_EMERGENCY: CategoryClinicalMapping(
        category=EmergencyCategory.GENERAL_MEDICAL_EMERGENCY,
        display_name="General Medical Emergency",
        description="Acute undifferentiated medical emergency requiring initial stabilization.",
        mandatory=RequirementTier(
            departments=["General Emergency"],
            specialists=["Emergency Physician"],
            equipment=["Oxygen Supply", "Vital Signs Monitor"],
            infrastructure=["Emergency Bed"],
            diagnostics=[],
        ),
        recommended=RequirementTier(
            departments=[],
            specialists=["Internal Medicine Physician"],
            equipment=["Ventilator"],
            infrastructure=["ICU Bed"],
            diagnostics=["X-Ray", "ECG", "Basic Lab Panel"],
        ),
        blood_bank_potentially_required=False,
    ),
}


def register_category_mapping(mapping: CategoryClinicalMapping) -> None:
    """Allow extending or overriding prototype category mappings at runtime/config."""
    CLINICAL_CATEGORY_MAPPINGS[mapping.category] = mapping


def get_category_mapping(category: EmergencyCategory) -> CategoryClinicalMapping:
    """Return the prototype mapping for a given emergency category."""
    return CLINICAL_CATEGORY_MAPPINGS[category]


def resolve_patient_requirements(
    category: EmergencyCategory,
    *,
    patient_overrides: dict[str, list[str]] | None = None,
    requires_blood_bank_override: bool | None = None,
) -> dict:
    """Compute effective requirements by combining category defaults with patient overrides.

    Patient overrides may include:
    - add_departments / remove_departments
    - add_specialists / remove_specialists
    - add_equipment_infrastructure / remove_equipment_infrastructure
    """
    mapping = get_category_mapping(category)
    overrides = patient_overrides or {}

    base_departments = list(
        dict.fromkeys(mapping.mandatory.departments + mapping.recommended.departments)
    )
    base_specialists = list(
        dict.fromkeys(mapping.mandatory.specialists + mapping.recommended.specialists)
    )
    base_equip_infra = list(
        dict.fromkeys(
            mapping.mandatory.equipment
            + mapping.mandatory.infrastructure
            + mapping.mandatory.diagnostics
            + mapping.recommended.equipment
            + mapping.recommended.infrastructure
            + mapping.recommended.diagnostics
        )
    )

    def _apply_delta(items: list[str], add_key: str, remove_key: str) -> list[str]:
        removed = set(overrides.get(remove_key, []))
        merged = [item for item in items if item not in removed]
        for extra in overrides.get(add_key, []):
            if extra not in merged:
                merged.append(extra)
        return merged

    effective_departments = _apply_delta(
        base_departments, "add_departments", "remove_departments"
    )
    effective_specialists = _apply_delta(
        base_specialists, "add_specialists", "remove_specialists"
    )
    effective_equip_infra = _apply_delta(
        base_equip_infra,
        "add_equipment_infrastructure",
        "remove_equipment_infrastructure",
    )

    requires_blood_bank = (
        requires_blood_bank_override
        if requires_blood_bank_override is not None
        else mapping.blood_bank_potentially_required
    )

    return {
        "mandatory_requirements": mapping.mandatory.to_dict(),
        "recommended_requirements": mapping.recommended.to_dict(),
        "required_departments": effective_departments,
        "required_specialists": effective_specialists,
        "required_equipment_infrastructure": effective_equip_infra,
        "requires_blood_bank": requires_blood_bank,
    }
