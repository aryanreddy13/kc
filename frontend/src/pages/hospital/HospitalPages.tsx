import { useCallback, useEffect, useState } from "react";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  MetricCard,
  PageHeader,
  ProvenanceBadge,
  StatusBadge,
} from "../../components/ui/CommonUI";
import { ConfirmDialog, ToastContainer, type ToastMessage } from "../../components/ui/DataWidgets";
import { useAuth } from "../../context/AuthContext";
import { alertService, hospitalService } from "../../services/domainServices";
import type { HospitalSummary, PreAlert } from "../../types/api";

export function HospitalDashboardPage() {
  const { user } = useAuth();
  const [alerts, setAlerts] = useState<PreAlert[]>([]);
  const [hospital, setHospital] = useState<HospitalSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const alertRes = await alertService.listIncomingHospitalAlerts();
      setAlerts(alertRes.items);
      if (user?.hospitalId) {
        const h = await hospitalService.getHospital(user.hospitalId);
        setHospital(h);
      } else {
        setHospital(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load hospital dashboard.");
    } finally {
      setLoading(false);
    }
  }, [user?.hospitalId]);

  useEffect(() => {
    void load();
  }, [load]);

  const nowMs = Date.now();
  const awaitingAck = alerts.filter((a) => a.status === "PENDING").length;
  const acknowledged = alerts.filter((a) => a.status === "ACKNOWLEDGED").length;
  const needsPrep = alerts.filter(
    (a) =>
      (a.status === "PENDING" || a.status === "ACKNOWLEDGED") &&
      a.preparation_status !== "READY"
  ).length;
  const overdueOrEscalated = alerts.filter(
    (a) =>
      a.status === "TIMED_OUT" ||
      (a.status === "PENDING" && new Date(a.expires_at).getTime() <= nowMs)
  ).length;

  return (
    <div>
      <PageHeader
        title="Hospital Emergency Desk"
        subtitle={
          hospital
            ? `${hospital.name} (${hospital.zone})`
            : "Incoming ambulance pre-alerts and readiness summary."
        }
        actions={
          <button
            type="button"
            onClick={() => void load()}
            className="rounded-md bg-blue-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-800"
          >
            Refresh
          </button>
        }
      />

      <div className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard title="Awaiting Acknowledgement" value={awaitingAck} tone="red" />
        <MetricCard title="Acknowledged Alerts" value={acknowledged} tone="green" />
        <MetricCard title="Requiring Preparation" value={needsPrep} tone="amber" />
        <MetricCard
          title="Overdue / Timed Out"
          value={overdueOrEscalated}
          tone="red"
        />
      </div>

      {loading ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : (
        <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3">
            <h2 className="text-sm font-bold text-slate-900">Current Readiness Summary</h2>
            {hospital?.readiness ? (
              <ProvenanceBadge
                source={hospital.readiness.data_source}
                freshness={hospital.readiness.data_freshness}
              />
            ) : (
              <StatusBadge label="UNAVAILABLE" tone="slate" />
            )}
          </div>

          {!hospital || !hospital.readiness ? (
            <div className="mt-3 text-xs text-slate-600">
              Readiness summary unavailable (no assigned hospital readiness record loaded).
            </div>
          ) : (
            <div className="mt-3 grid grid-cols-2 gap-4 text-xs sm:grid-cols-4">
              <div>
                <p className="text-slate-500">ED Status</p>
                <p className="font-bold text-slate-900">{hospital.ed_status}</p>
              </div>
              <div>
                <p className="text-slate-500">ICU Beds Available</p>
                <p className="font-bold text-slate-900">
                  {hospital.readiness.available_icu_beds} / {hospital.total_icu_beds}
                </p>
              </div>
              <div>
                <p className="text-slate-500">ED Beds Available</p>
                <p className="font-bold text-slate-900">
                  {hospital.readiness.available_emergency_beds} /{" "}
                  {hospital.total_emergency_beds}
                </p>
              </div>
              <div>
                <p className="text-slate-500">Confirmation</p>
                <p className="font-bold text-slate-900">
                  {hospital.readiness.confirmation_status}
                </p>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export function HospitalIncomingAlertsPage() {
  const [alerts, setAlerts] = useState<PreAlert[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [submittingId, setSubmittingId] = useState<string | null>(null);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  const [ackTarget, setAckTarget] = useState<PreAlert | null>(null);
  const [ackNotes, setAckNotes] = useState("");
  const [rejectTarget, setRejectTarget] = useState<PreAlert | null>(null);
  const [rejectReason, setRejectReason] = useState("");
  const [rejectError, setRejectError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await alertService.listIncomingHospitalAlerts();
      setAlerts(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load incoming alerts.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const addToast = (tone: ToastMessage["tone"], text: string) => {
    setToasts((prev) => [...prev, { id: `${Date.now()}-${Math.random()}`, tone, text }]);
  };

  const confirmAcknowledge = async () => {
    if (!ackTarget || submittingId) return;
    setSubmittingId(ackTarget.id);
    try {
      const ack = await alertService.acknowledgeAlert(
        ackTarget.id,
        "PREPARING",
        ackNotes.trim() || undefined
      );
      addToast("success", `Alert acknowledged (${ack.status}, prep: ${ack.preparation_status}).`);
      setAckTarget(null);
      setAckNotes("");
      await load();
    } catch (err) {
      addToast("error", err instanceof Error ? err.message : "Acknowledgement failed.");
    } finally {
      setSubmittingId(null);
    }
  };

  const confirmReject = async () => {
    if (!rejectTarget || submittingId) return;
    if (rejectReason.trim().length < 3) {
      setRejectError("Please provide a rejection reason (at least 3 characters).");
      return;
    }
    setRejectError(null);
    setSubmittingId(rejectTarget.id);
    try {
      await alertService.unableToAcceptAlert(rejectTarget.id, rejectReason.trim(), true);
      addToast("warning", "Reported unable to accept; dispatcher reassessment initiated.");
      setRejectTarget(null);
      setRejectReason("");
      await load();
    } catch (err) {
      addToast("error", err instanceof Error ? err.message : "Failed to reject alert.");
    } finally {
      setSubmittingId(null);
    }
  };

  const handlePrepUpdate = async (
    alertId: string,
    prep: "PREPARING" | "READY" | "UNABLE"
  ) => {
    if (submittingId) return;
    setSubmittingId(alertId);
    try {
      const res = await alertService.updatePreparation(alertId, prep);
      addToast("success", `Preparation updated to ${res.preparation_status}.`);
      await load();
    } catch (err) {
      addToast("error", err instanceof Error ? err.message : "Preparation update failed.");
    } finally {
      setSubmittingId(null);
    }
  };

  return (
    <div>
      <PageHeader
        title="Incoming Ambulance Pre-Alerts"
        subtitle="Acknowledge incoming cases, report inability to accept, and update preparation status."
        actions={
          <button
            type="button"
            onClick={() => void load()}
            className="rounded-md bg-blue-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-800"
          >
            Refresh
          </button>
        }
      />

      {loading ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : alerts.length === 0 ? (
        <EmptyState
          title="No incoming pre-alerts"
          description="Pre-alerts addressed to your assigned hospital will appear here."
        />
      ) : (
        <div className="space-y-4">
          {alerts.map((a) => {
            const pat = (a.payload_snapshot?.patient ?? {}) as {
              case_ref?: string;
              emergency_category?: string;
              severity?: string;
              symptoms?: string[];
            };
            const amb = (a.payload_snapshot?.ambulance ?? {}) as {
              ambulance_ref?: string;
              estimated_arrival_minutes?: number;
            };
            const prep = (a.payload_snapshot?.hospital_preparation ?? {}) as {
              required_specialists?: string[];
              required_equipment_infrastructure?: string[];
            };
            const rec = (a.payload_snapshot?.recommendation ?? {}) as {
              data_source?: string;
              data_freshness?: string;
            };
            const isBusy = submittingId === a.id;

            return (
              <div
                key={a.id}
                className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-bold text-slate-900">
                      {pat.case_ref ?? a.case_id.slice(0, 8)}
                    </span>
                    <StatusBadge
                      label={a.priority}
                      tone={a.priority === "CRITICAL" ? "red" : "amber"}
                    />
                    <StatusBadge label={`Alert: ${a.status}`} tone="blue" />
                    <StatusBadge label={`Prep: ${a.preparation_status}`} tone="slate" />
                    <ProvenanceBadge
                      source={rec.data_source ?? a.notification_mode}
                      freshness={rec.data_freshness}
                    />
                  </div>
                  <span className="text-xs text-slate-500">
                    Deadline: {new Date(a.expires_at).toLocaleTimeString()}
                  </span>
                </div>

                <div className="mt-3 grid grid-cols-1 gap-3 text-xs sm:grid-cols-3">
                  <div>
                    <p className="font-semibold text-slate-700">Emergency & Severity</p>
                    <p className="text-slate-600">
                      {pat.emergency_category ?? "UNKNOWN"} ({pat.severity ?? "UNKNOWN"})
                    </p>
                  </div>
                  <div>
                    <p className="font-semibold text-slate-700">Ambulance & ETA</p>
                    <p className="text-slate-600">
                      {amb.ambulance_ref ?? "Ambulance"} ·{" "}
                      {amb.estimated_arrival_minutes != null
                        ? `${amb.estimated_arrival_minutes} min`
                        : "ETA N/A"}
                    </p>
                  </div>
                  <div>
                    <p className="font-semibold text-slate-700">Required Prep</p>
                    <p className="text-slate-600">
                      {[
                        ...(prep.required_specialists ?? []),
                        ...(prep.required_equipment_infrastructure ?? []).slice(0, 3),
                      ].join(", ") || "Standard ED"}
                    </p>
                  </div>
                </div>

                <div className="mt-4 flex flex-wrap gap-2">
                  {a.status === "PENDING" ? (
                    <>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => setAckTarget(a)}
                        className="rounded bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
                      >
                        Acknowledge Receipt
                      </button>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => {
                          setRejectError(null);
                          setRejectTarget(a);
                        }}
                        className="rounded bg-red-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-800 disabled:opacity-50"
                      >
                        Unable to Accept
                      </button>
                    </>
                  ) : null}

                  {a.status === "PENDING" || a.status === "ACKNOWLEDGED" ? (
                    <>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handlePrepUpdate(a.id, "PREPARING")}
                        className="rounded border border-slate-300 px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                      >
                        Mark Preparing
                      </button>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handlePrepUpdate(a.id, "READY")}
                        className="rounded border border-emerald-300 bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-800 hover:bg-emerald-100 disabled:opacity-50"
                      >
                        Mark Team Ready
                      </button>
                    </>
                  ) : null}
                </div>
              </div>
            );
          })}
        </div>
      )}

      <ConfirmDialog
        open={ackTarget !== null}
        title="Confirm Alert Acknowledgement"
        message="Acknowledge receipt of this emergency case and begin team preparation?"
        confirmLabel="Confirm Acknowledge"
        onConfirm={() => void confirmAcknowledge()}
        onCancel={() => setAckTarget(null)}
      />

      {rejectTarget ? (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
        >
          <div className="w-full max-w-md rounded-lg bg-white p-6 shadow-xl">
            <h2 className="text-base font-bold text-slate-900">
              Report Unable to Accept Patient
            </h2>
            <p className="mt-1 text-xs text-slate-600">
              A mandatory clinical/operational reason is required and will trigger dispatcher reassessment.
            </p>
            {rejectError ? (
              <p role="alert" className="mt-2 text-xs font-semibold text-red-700">
                {rejectError}
              </p>
            ) : null}
            <textarea
              aria-label="Rejection reason"
              rows={3}
              value={rejectReason}
              onChange={(e) => setRejectReason(e.target.value)}
              placeholder="e.g. CT scanner unavailable / ICU at full capacity"
              className="mt-3 w-full rounded border border-slate-300 p-2 text-sm"
            />
            <div className="mt-4 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setRejectTarget(null)}
                className="rounded border border-slate-300 px-3 py-1.5 text-xs font-semibold"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={submittingId !== null}
                onClick={() => void confirmReject()}
                className="rounded bg-red-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-800 disabled:opacity-50"
              >
                Confirm Rejection
              </button>
            </div>
          </div>
        </div>
      ) : null}

      <ToastContainer
        toasts={toasts}
        onDismiss={(id) => setToasts((prev) => prev.filter((t) => t.id !== id))}
      />
    </div>
  );
}
