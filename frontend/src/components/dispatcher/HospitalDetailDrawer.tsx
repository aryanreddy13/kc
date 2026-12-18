import { ProvenanceBadge, StatusBadge } from "../ui/CommonUI";
import type { HospitalSummary } from "../../types/api";

export function HospitalDetailDrawer({
  hospital,
  onClose,
}: {
  hospital: HospitalSummary | null;
  onClose: () => void;
}) {
  if (!hospital) return null;
  const r = hospital.readiness;

  return (
    <aside
      aria-label="Hospital details drawer"
      className="fixed inset-y-0 right-0 z-50 w-full max-w-md overflow-y-auto border-l border-slate-200 bg-white p-6 shadow-2xl"
    >
      <div className="flex items-start justify-between gap-3 border-b border-slate-200 pb-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            {hospital.hospital_code} · {hospital.ownership_type}
          </p>
          <h2 className="mt-1 text-lg font-bold text-slate-900">{hospital.name}</h2>
          <p className="mt-1 text-xs text-slate-600">
            {hospital.address} ({hospital.zone})
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close hospital details"
          className="rounded-md border border-slate-300 px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-100"
        >
          Close
        </button>
      </div>

      <div className="mt-4 space-y-4 text-sm">
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge
            label={`ED: ${hospital.ed_status}`}
            tone={
              hospital.ed_status === "OPEN"
                ? "green"
                : hospital.ed_status === "LIMITED"
                  ? "amber"
                  : "red"
            }
          />
          <ProvenanceBadge
            source={r?.data_source}
            freshness={r?.data_freshness}
          />
          {r ? (
            <StatusBadge
              label={r.confirmation_status}
              tone={r.confirmation_status === "CONFIRMED" ? "green" : "amber"}
            />
          ) : null}
        </div>

        {hospital.is_simulated ? (
          <div className="rounded-md border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
            <strong>SIMULATED DATA:</strong> {hospital.simulation_disclaimer}
          </div>
        ) : null}

        <div className="grid grid-cols-2 gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
          <div>
            <p className="text-slate-500">Available ICU Beds</p>
            <p className="font-bold text-slate-900">
              {r ? `${r.available_icu_beds} / ${hospital.total_icu_beds}` : "UNKNOWN"}
            </p>
          </div>
          <div>
            <p className="text-slate-500">Available Emergency Beds</p>
            <p className="font-bold text-slate-900">
              {r
                ? `${r.available_emergency_beds} / ${hospital.total_emergency_beds}`
                : "UNKNOWN"}
            </p>
          </div>
          <div>
            <p className="text-slate-500">Ventilators</p>
            <p className="font-bold text-slate-900">
              {r
                ? `${r.available_ventilators} / ${hospital.total_ventilators}`
                : "UNKNOWN"}
            </p>
          </div>
          <div>
            <p className="text-slate-500">Oxygen Availability</p>
            <p className="font-bold text-slate-900">
              {r ? (r.oxygen_available ? "Available" : "Unavailable") : "UNKNOWN"}
            </p>
          </div>
        </div>

        <div>
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Equipment & Diagnostics
          </h3>
          <div className="mt-2 flex flex-wrap gap-1.5">
            <StatusBadge
              label={`CT: ${r?.ct_available ? "Ready" : "No/Down"}`}
              tone={r?.ct_available ? "green" : "slate"}
            />
            <StatusBadge
              label={`MRI: ${r?.mri_available ? "Ready" : "No/Down"}`}
              tone={r?.mri_available ? "green" : "slate"}
            />
            <StatusBadge
              label={`Blood Bank: ${r?.blood_bank_available ? "Ready" : "No/Down"}`}
              tone={r?.blood_bank_available ? "green" : "slate"}
            />
          </div>
        </div>

        <div>
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Specialist Departments
          </h3>
          <p className="mt-1 text-xs text-slate-700">
            {hospital.specialist_departments.length > 0
              ? hospital.specialist_departments.join(", ")
              : "None listed"}
          </p>
        </div>

        <div className="border-t border-slate-200 pt-3 text-xs text-slate-500">
          Last updated:{" "}
          {r?.last_updated_at
            ? new Date(r.last_updated_at).toLocaleString()
            : "Unknown"}
        </div>
      </div>
    </aside>
  );
}
