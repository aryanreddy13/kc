# Clinical Governance & Unvalidated Prototype Assumptions

> **IMPORTANT NOTICE:**  
> All clinical mappings, eligibility rules, FCAW weights, scoring curves, and flood-risk heuristics documented below are **UNVALIDATED PROTOTYPE ASSUMPTIONS** created for software architecture demonstration only. They **MUST NOT** be used for real-world clinical triage or ambulance dispatch without formal review, modification, and sign-off by qualified emergency medicine clinicians and hospital governance bodies.

---

## 1. Emergency Category-to-Capability Mappings (`app/services/clinical_mapping.py`)

| Category | Mandatory Requirements (Hard Filter) | Recommended Requirements (Soft Scoring) | Blood Bank Default |
|---|---|---|---|
| `CARDIAC_EMERGENCY` | Dept: General Emergency, Cardiac Emergency Care; Spec: Emergency Physician; Equip: Cardiac Monitor, Defibrillator, Oxygen Supply; Infra: Emergency Bed; Diag: ECG | Dept: Cardiology; Spec: Cardiologist; Equip: Ventilator, Infusion Pump; Infra: ICU Bed, Cath Lab; Diag: Troponin Assay, Echocardiography, X-Ray | `false` |
| `STROKE` | Dept: General Emergency, Stroke Care; Spec: Emergency Physician; Equip: Oxygen Supply; Infra: Emergency Bed; Diag: CT Scan | Dept: Neurology, Neurosurgery; Spec: Neurologist, Neurosurgeon; Equip: Ventilator; Infra: ICU Bed, Stroke Unit; Diag: MRI, CT Angiography | `false` |
| `MAJOR_TRAUMA` | Dept: General Emergency, Trauma Care; Spec: Trauma Team; Equip: Oxygen Supply, Airway Management Kit; Infra: Emergency Bed, Operation Theatre; Diag: X-Ray | Dept: Neurosurgery; Spec: Trauma Surgeon, Orthopaedic Surgeon, Anesthesiologist; Equip: Ventilator, Rapid Infuser; Infra: ICU Bed, Blood Bank; Diag: CT Scan, FAST Ultrasound | `true` |
| `ROAD_TRAFFIC_ACCIDENT` | Dept: General Emergency, Trauma Care; Spec: Emergency Physician; Equip: Oxygen Supply, Immobilization Equipment; Infra: Emergency Bed; Diag: X-Ray | Dept: Neurosurgery; Spec: Trauma Surgeon, Orthopaedic Surgeon; Equip: Ventilator; Infra: Operation Theatre, ICU Bed, Blood Bank; Diag: CT Scan, FAST Ultrasound | `true` |
| `RESPIRATORY_EMERGENCY` | Dept: General Emergency; Spec: Emergency Physician; Equip: Oxygen Supply, Pulse Oximeter, Nebulizer; Infra: Emergency Bed; Diag: X-Ray | Spec: Pulmonologist, Intensivist; Equip: Ventilator, BiPAP/CPAP; Infra: ICU Bed; Diag: ABG Analyzer, CT Scan | `false` |
| `OBSTETRIC_EMERGENCY` | Dept: General Emergency, Obstetrics; Spec: Obstetrician; Equip: Oxygen Supply, Fetal Monitor; Infra: Emergency Bed | Dept: Paediatrics; Spec: Anesthesiologist, Neonatologist; Equip: Neonatal Resuscitation Kit; Infra: Operation Theatre, Blood Bank, ICU Bed; Diag: Ultrasound | `true` |
| `PEDIATRIC_EMERGENCY` | Dept: General Emergency, Paediatrics; Spec: Paediatrician; Equip: Pediatric Airway Kit, Oxygen Supply; Infra: Emergency Bed | Dept: Trauma Care; Spec: Pediatric Intensivist; Equip: Pediatric Ventilator; Infra: PICU / ICU Bed; Diag: X-Ray, Blood Gas Analyzer | `false` |
| `BURNS` | Dept: General Emergency; Spec: Emergency Physician; Equip: Oxygen Supply, Fluid Resuscitation Supplies; Infra: Emergency Bed | Dept: Trauma Care; Spec: Burns / Plastic Surgeon, Intensivist; Equip: Ventilator; Infra: ICU Bed, Operation Theatre, Isolation / Burn Unit; Diag: ABG Analyzer, X-Ray | `true` |
| `SEVERE_INFECTION_SEPSIS` | Dept: General Emergency; Spec: Emergency Physician; Equip: Oxygen Supply, IV Infusion Pump; Infra: Emergency Bed; Diag: Blood Culture / Lab Panel | Spec: Intensivist, Infectious Disease Specialist; Equip: Ventilator; Infra: ICU Bed; Diag: Lactate Assay, X-Ray, CT Scan | `false` |
| `GENERAL_MEDICAL_EMERGENCY` | Dept: General Emergency; Spec: Emergency Physician; Equip: Oxygen Supply, Vital Signs Monitor; Infra: Emergency Bed | Spec: Internal Medicine Physician; Equip: Ventilator; Infra: ICU Bed; Diag: X-Ray, ECG, Basic Lab Panel | `false` |

### Key Clinical Questions for Reviewer Sign-Off
1. Should `CT Scan` be mandatory or recommended for `MAJOR_TRAUMA` / `ROAD_TRAFFIC_ACCIDENT`?
2. Should `ICU Bed` or `Cath Lab` be mandatory for `CARDIAC_EMERGENCY` (e.g., STEMI vs non-STEMI)?
3. Should `Obstetrics` / `Paediatrics` specialist headcount be mandatory when `specialists_on_duty` is reported?

---

## 2. Hard Eligibility Logic & Baseline ED Assumptions (`app/services/fcaw/eligibility.py`)

- **Eligibility States:**
  - `ELIGIBLE`: All mandatory requirements are `AVAILABLE`, readiness is `FRESH` or `AGING`, and `confirmation_status` is `CONFIRMED`.
  - `INELIGIBLE`: At least one mandatory requirement is `UNAVAILABLE` (or `ed_status == CLOSED` or `confirmation_status == DIVERTING`). Never scored.
  - `UNVERIFIED`: No mandatory requirement is `UNAVAILABLE`, but one or more are `UNKNOWN` or `STALE` (or `confirmation_status == UNCONFIRMED`). Never scored or recommended.
- **Unvalidated Baseline ED Assumption (`_BASELINE_ED_ITEMS`):**
  - Bedside devices (`Cardiac Monitor`, `Defibrillator`, `ECG`, `Pulse Oximeter`, `Nebulizer`, `Airway Management Kit`, `Immobilization Equipment`, `Fetal Monitor`, `Pediatric Airway Kit`, `Fluid Resuscitation Supplies`, `IV Infusion Pump`, `Vital Signs Monitor`, `Blood Culture / Lab Panel`) are currently assumed available if `has_general_emergency == True` and `ed_status != CLOSED`. Clinicians must confirm whether hospitals should report these explicitly.
- **`EDStatus.LIMITED`:** Currently treated as `AVAILABLE` in the eligibility filter (penalized in `staff_and_readiness` scoring: `15/30` vs `30/30` for `OPEN`). Clinicians must confirm if `LIMITED` should trigger `UNVERIFIED` or conditional exclusion.

---

## 3. FCAW Weights & Scoring Factor Assumptions (`app/services/fcaw/weights.py`, `scoring.py`)

### Prototype Default Weights (All 10 Emergency Categories)
| Factor | Prototype Weight | Status |
|---|---:|---|
| `clinical_capability_fit` | 30% | Unvalidated prototype default |
| `infrastructure_availability` | 20% | Unvalidated prototype default |
| `travel_eta_suitability` | 20% | Unvalidated prototype default |
| `staff_and_readiness` | 15% | Unvalidated prototype default |
| `predicted_capacity_at_arrival` | 10% | Unvalidated prototype default |
| `data_reliability` | 5% | Unvalidated prototype default |
| **Total** | **100%** | Awaiting clinician review |

### Factor Curves & Assumptions Requiring Review
- **`infrastructure_availability`:** Mandatory patient-relevant infrastructure items are weighted `2.0x` vs `1.0x` for recommended/override items.
- **`travel_eta_suitability`:** Linear decay from `10.0 min` (`100.0`) to `60.0 min` (`0.0`). Clinicians must validate whether category-specific golden-hour curves (e.g., Stroke thrombolysis window vs Trauma) are needed.
- **`staff_and_readiness`:** `ED=OPEN (30)` / `LIMITED (15)`, `emergency_team_ready (30)`, `specialist_response_time_mins` linear `0–30m (25)`, `on_duty_doctors * 1.5` capped at `15`.
- **`predicted_capacity_at_arrival`:** Inverse of predicted occupancy `%`: `clamp(100 - occ, 0, 100)`.
- **`data_reliability`:** Demonstration assumptions: `LIVE=100`, `MANUAL=80`, `SIMULATED=50`; `FRESH=100`, `AGING=60`, `STALE=0`; `CONFIRMED=100`, `UNCONFIRMED=40`, `DIVERTING=0` (weights `0.4 / 0.4 / 0.2`).

---

## 4. Weather & Flood Corridor Heuristics (`app/services/weather_service.py`)

- Rainfall thresholds (`LOW` 0%, `MODERATE` +10%, `HIGH` +25%, `SEVERE` +45%) and the 6 Mumbai flood corridors are **prototype heuristics**, NOT verified BMC/IMD road-closure or waterlogging telemetry.
