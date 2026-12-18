import React, { useCallback, useEffect, useState } from "react";
import {
  ErrorState,
  LoadingState,
  PageHeader,
  ProvenanceBadge,
  StatusBadge,
} from "../../components/ui/CommonUI";
import { ConfirmDialog, ToastContainer, type ToastMessage } from "../../components/ui/DataWidgets";
import { useAuth } from "../../context/AuthContext";
import { hospitalService, type ReadinessPatchInput } from "../../services/domainServices";
import type { ConfirmationStatus, DataSource, EDStatus, HospitalSummary } from "../../types/api";

function toNumericOrUndefined(raw: string): number | undefined {
  const trimmed = raw.trim();
  if (trimmed === "") return undefined; // Preserve unknown/unreported rather than converting to 0
  return Number(trimmed);
}

export function HospitalReadinessPage() {
  const { user } = useAuth();
  const [hospitals, setHospitals] = useState<HospitalSummary[]>([]);
  const [selectedHospitalId, setSelectedHospitalId] = useState<string>(
    user?.hospitalId ?? ""
  );
  const [hospital, setHospital] = useState<HospitalSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  // String state distinguishes "" (unknown/unreported) from "0"
  const [icuBeds, setIcuBeds] = useState("");
  const [edBeds, setEdBeds] = useState("");
  const [ventilators, setVentilators] = useState("");
  const [onDutyDoctors, setOnDutyDoctors] = useState("");
  const [oxygenAvailable, setOxygenAvailable] = useState(true);
  const [ctAvailable, setCtAvailable] = useState(false);
  const [mriAvailable, setMriAvailable] = useState(false);
  const [emergencyTeamReady, setEmergencyTeamReady] = useState(true);
  const [edStatus, setEdStatus] = useState<EDStatus>("OPEN");
  const [confirmationStatus, setConfirmationStatus] =
    useState<ConfirmationStatus>("CONFIRMED");
  const [dataSource, setDataSource] = useState<DataSource>("MANUAL");

  const populateForm = (h: HospitalSummary) => {
    setHospital(h);
    setEdStatus(h.ed_status);
    const r = h.readiness;
    if (!r) {
      setIcuBeds("");
      setEdBeds("");
      setVentilators("");
      setOnDutyDoctors("");
      return;
    }
    setIcuBeds(String(r.available_icu_beds));
    setEdBeds(String(r.available_emergency_beds));
    setVentilators(String(r.available_ventilators));
    setOnDutyDoctors(String(r.on_duty_doctors));
    setOxygenAvailable(r.oxygen_available);
    setCtAvailable(r.ct_available);
    setMriAvailable(r.mri_available);
    setEmergencyTeamReady(r.emergency_team_ready);
    setConfirmationStatus(r.confirmation_status);
    setDataSource(r.data_source === "SIMULATED" ? "MANUAL" : r.data_source);
  };

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      if (user?.role === "HOSPITAL_STAFF") {
        if (!user.hospitalId) {
          setError("Your staff token has no assigned hospital_id.");
          setLoading(false);
          return;
        }
        const h = await hospitalService.getHospital(user.hospitalId);
        setSelectedHospitalId(h.id);
        populateForm(h);
      } else {
        const list = await hospitalService.listHospitals();
        setHospitals(list.items);
        const targetId = selectedHospitalId || list.items[0]?.id || "";
        if (targetId) {
          setSelectedHospitalId(targetId);
          const h = await hospitalService.getHospital(targetId);
          populateForm(h);
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load hospital readiness.");
    } finally {
      setLoading(false);
    }
  }, [user?.role, user?.hospitalId, selectedHospitalId]);

  useEffect(() => {
    void load();
  }, [load]);

  const validateAndRequestConfirm = (e: React.FormEvent) => {
    e.preventDefault();
    setValidationError(null);
    const numericPairs: [string, string][] = [
      ["Available ICU beds", icuBeds],
      ["Available emergency beds", edBeds],
      ["Available ventilators", ventilators],
      ["On-duty doctors", onDutyDoctors],
    ];
    for (const [label, raw] of numericPairs) {
      if (raw.trim() === "") continue; // blank = unknown/unreported (omitted from PATCH)
      const val = Number(raw);
      if (!Number.isInteger(val) || val < 0) {
        setValidationError(`${label} must be a non-negative whole number (or leave blank if unknown).`);
        return;
      }
    }
    setConfirmOpen(true);
  };

  const executeSave = async () => {
    if (!hospital || saving) return;
    setSaving(true);
    setValidationError(null);
    try {
      const payload: ReadinessPatchInput = {
        available_icu_beds: toNumericOrUndefined(icuBeds),
        available_emergency_beds: toNumericOrUndefined(edBeds),
        available_ventilators: toNumericOrUndefined(ventilators),
        on_duty_doctors: toNumericOrUndefined(onDutyDoctors),
        oxygen_available: oxygenAvailable,
        ct_available: ctAvailable,
        mri_available: mriAvailable,
        emergency_team_ready: emergencyTeamReady,
        ed_status: edStatus,
        confirmation_status: confirmationStatus,
        data_source: dataSource,
        change_reason: "HOSPITAL_STAFF_UPDATE",
      };
      await hospitalService.patchReadiness(hospital.id, payload);
      setToasts((prev) => [
        ...prev,
        {
          id: String(Date.now()),
          tone: "success",
          text: `Readiness saved (${dataSource}, ${confirmationStatus}).`,
        },
      ]);
      await load();
    } catch (err) {
      setValidationError(err instanceof Error ? err.message : "Failed to save readiness.");
    } finally {
      setSaving(false);
      setConfirmOpen(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Hospital Readiness Management"
        subtitle="Update live/manual capacity. Leave fields blank if unknown (never silently converted to 0)."
      />

      {user?.role === "ADMIN" && hospitals.length > 0 ? (
        <div className="mb-4 rounded-lg border border-slate-200 bg-white p-3">
          <label htmlFor="select-hosp" className="mr-2 text-xs font-semibold text-slate-700">
            Select Hospital:
          </label>
          <select
            id="select-hosp"
            value={selectedHospitalId}
            onChange={(e) => setSelectedHospitalId(e.target.value)}
            className="rounded border border-slate-300 px-2.5 py-1 text-xs"
          >
            {hospitals.map((h) => (
              <option key={h.id} value={h.id}>
                {h.name}
              </option>
            ))}
          </select>
        </div>
      ) : null}

      {loading ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : !hospital ? null : (
        <form
          onSubmit={validateAndRequestConfirm}
          className="space-y-6 rounded-lg border border-slate-200 bg-white p-6 shadow-sm"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-4">
            <div>
              <h2 className="text-base font-bold text-slate-900">{hospital.name}</h2>
              <p className="text-xs text-slate-500">
                Last updated:{" "}
                {hospital.readiness?.last_updated_at
                  ? new Date(hospital.readiness.last_updated_at).toLocaleString()
                  : "Unknown"}
              </p>
            </div>
            <div className="flex items-center gap-2">
              <ProvenanceBadge
                source={hospital.readiness?.data_source}
                freshness={hospital.readiness?.data_freshness}
              />
              {hospital.is_simulated ? (
                <StatusBadge label="SIMULATED HOSPITAL" tone="amber" />
              ) : null}
            </div>
          </div>

          {validationError ? (
            <div
              role="alert"
              className="rounded border border-red-200 bg-red-50 p-3 text-xs font-semibold text-red-800"
            >
              {validationError}
            </div>
          ) : null}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <label htmlFor="icu-beds" className="block text-xs font-semibold text-slate-700">
                Available ICU Beds (Max {hospital.total_icu_beds})
              </label>
              <input
                id="icu-beds"
                type="number"
                value={icuBeds}
                onChange={(e) => setIcuBeds(e.target.value)}
                placeholder="Unknown"
                className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-sm"
              />
            </div>
            <div>
              <label htmlFor="ed-beds" className="block text-xs font-semibold text-slate-700">
                Available ED Beds (Max {hospital.total_emergency_beds})
              </label>
              <input
                id="ed-beds"
                type="number"
                value={edBeds}
                onChange={(e) => setEdBeds(e.target.value)}
                placeholder="Unknown"
                className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-sm"
              />
            </div>
            <div>
              <label htmlFor="vents" className="block text-xs font-semibold text-slate-700">
                Available Ventilators (Max {hospital.total_ventilators})
              </label>
              <input
                id="vents"
                type="number"
                value={ventilators}
                onChange={(e) => setVentilators(e.target.value)}
                placeholder="Unknown"
                className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-sm"
              />
            </div>
            <div>
              <label htmlFor="docs" className="block text-xs font-semibold text-slate-700">
                On-Duty Doctors
              </label>
              <input
                id="docs"
                type="number"
                value={onDutyDoctors}
                onChange={(e) => setOnDutyDoctors(e.target.value)}
                placeholder="Unknown"
                className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-sm"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label htmlFor="ed-status" className="block text-xs font-semibold text-slate-700">
                ED Status
              </label>
              <select
                id="ed-status"
                value={edStatus}
                onChange={(e) => setEdStatus(e.target.value as EDStatus)}
                className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-sm"
              >
                <option value="OPEN">OPEN</option>
                <option value="LIMITED">LIMITED</option>
                <option value="CLOSED">CLOSED</option>
              </select>
            </div>
            <div>
              <label htmlFor="conf-status" className="block text-xs font-semibold text-slate-700">
                Confirmation Status
              </label>
              <select
                id="conf-status"
                value={confirmationStatus}
                onChange={(e) =>
                  setConfirmationStatus(e.target.value as ConfirmationStatus)
                }
                className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-sm"
              >
                <option value="CONFIRMED">CONFIRMED</option>
                <option value="UNCONFIRMED">UNCONFIRMED</option>
                <option value="DIVERTING">DIVERTING</option>
              </select>
            </div>
            <div>
              <label htmlFor="data-source" className="block text-xs font-semibold text-slate-700">
                Data Source
              </label>
              <select
                id="data-source"
                value={dataSource}
                onChange={(e) => setDataSource(e.target.value as DataSource)}
                className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-sm"
              >
                <option value="MANUAL">MANUAL</option>
                <option value="LIVE">LIVE</option>
              </select>
            </div>
          </div>

          <div className="flex flex-wrap gap-6 text-xs font-medium text-slate-700">
            <label className="inline-flex items-center gap-2">
              <input
                type="checkbox"
                checked={oxygenAvailable}
                onChange={(e) => setOxygenAvailable(e.target.checked)}
              />
              Oxygen Available
            </label>
            <label className="inline-flex items-center gap-2">
              <input
                type="checkbox"
                checked={ctAvailable}
                onChange={(e) => setCtAvailable(e.target.checked)}
              />
              CT Scan Available
            </label>
            <label className="inline-flex items-center gap-2">
              <input
                type="checkbox"
                checked={mriAvailable}
                onChange={(e) => setMriAvailable(e.target.checked)}
              />
              MRI Available
            </label>
            <label className="inline-flex items-center gap-2">
              <input
                type="checkbox"
                checked={emergencyTeamReady}
                onChange={(e) => setEmergencyTeamReady(e.target.checked)}
              />
              Emergency Team Ready
            </label>
          </div>

          <div>
            <button
              type="submit"
              disabled={saving}
              className="rounded-md bg-blue-700 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-800 disabled:opacity-50"
            >
              Save Readiness Update
            </button>
          </div>
        </form>
      )}

      <ConfirmDialog
        open={confirmOpen}
        title="Confirm Hospital Readiness Update"
        message="Publish updated readiness and capacity values to the Golden-Hour registry?"
        confirmLabel="Save Readiness"
        onConfirm={() => void executeSave()}
        onCancel={() => setConfirmOpen(false)}
      />

      <ToastContainer
        toasts={toasts}
        onDismiss={(id) => setToasts((prev) => prev.filter((t) => t.id !== id))}
      />
    </div>
  );
}
