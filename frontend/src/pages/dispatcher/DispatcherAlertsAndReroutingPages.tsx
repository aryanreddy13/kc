import { useCallback, useEffect, useState } from "react";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  ProvenanceBadge,
  StatusBadge,
} from "../../components/ui/CommonUI";
import { ConfirmDialog, DataTable, ToastContainer, type ToastMessage } from "../../components/ui/DataWidgets";
import { MumbaiOperationsMap } from "../../components/map/MumbaiOperationsMap";
import { RoutingPanel } from "../../components/dispatcher/RoutingPanel";
import {
  alertService,
  hospitalService,
  reroutingService,
  routingService,
} from "../../services/domainServices";
import type { HospitalSummary, PreAlert, RerouteEvent, RouteEstimate } from "../../types/api";

export function DispatcherAlertsPage() {
  const [alerts, setAlerts] = useState<PreAlert[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [escalateTarget, setEscalateTarget] = useState<PreAlert | null>(null);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await alertService.listPreAlerts();
      setAlerts(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load pre-alerts.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleProcessTimeouts = async () => {
    try {
      const res = await alertService.processTimeouts();
      setToasts((prev) => [
        ...prev,
        {
          id: String(Date.now()),
          tone: "info",
          text: `Timeouts processed: ${res.timed_out_alerts} timed out, ${res.escalations_triggered} escalated.`,
        },
      ]);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Timeout poll failed.");
    }
  };

  const confirmEscalate = async () => {
    if (!escalateTarget) return;
    try {
      const ev = await alertService.escalatePreAlert(
        escalateTarget.id,
        "Manual dispatcher escalation"
      );
      setToasts((prev) => [
        ...prev,
        {
          id: ev.id,
          tone: "warning",
          text: `Escalation recorded (${ev.escalation_provider}: ${ev.escalation_status})`,
        },
      ]);
    } catch (err) {
      setToasts((prev) => [
        ...prev,
        {
          id: String(Date.now()),
          tone: "error",
          text: err instanceof Error ? err.message : "Escalation failed.",
        },
      ]);
    } finally {
      setEscalateTarget(null);
    }
  };

  return (
    <div>
      <PageHeader
        title="Pre-Alert & Acknowledgement Monitoring"
        subtitle="Track Resend/SIMULATED delivery, hospital acknowledgements, and PagerDuty escalations."
        actions={
          <button
            type="button"
            onClick={() => void handleProcessTimeouts()}
            className="rounded-md bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-700"
          >
            Check Deadlines & Escalate
          </button>
        }
      />

      {loading ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : alerts.length === 0 ? (
        <EmptyState title="No pre-alerts dispatched yet" />
      ) : (
        <DataTable
          rowKey={(a) => a.id}
          rows={alerts}
          columns={[
            { key: "id", header: "Alert ID", render: (a) => a.id.slice(0, 8) },
            {
              key: "priority",
              header: "Priority",
              render: (a) => (
                <StatusBadge
                  label={a.priority}
                  tone={a.priority === "CRITICAL" ? "red" : "amber"}
                />
              ),
            },
            { key: "status", header: "Ack Status", render: (a) => a.status },
            { key: "prep", header: "Preparation", render: (a) => a.preparation_status },
            {
              key: "delivery",
              header: "Notification",
              render: (a) => (
                <ProvenanceBadge
                  source={a.notification_mode}
                  freshness={a.delivery_status}
                />
              ),
            },
            {
              key: "action",
              header: "Action",
              render: (a) => (
                <button
                  type="button"
                  onClick={() => setEscalateTarget(a)}
                  className="rounded bg-red-700 px-2.5 py-1 text-xs font-semibold text-white hover:bg-red-800"
                >
                  Escalate
                </button>
              ),
            },
          ]}
        />
      )}

      <ConfirmDialog
        open={escalateTarget !== null}
        title="Confirm PagerDuty Escalation"
        message="Trigger an escalation event for this pre-alert?"
        confirmLabel="Trigger Escalation"
        onConfirm={() => void confirmEscalate()}
        onCancel={() => setEscalateTarget(null)}
      />

      <ToastContainer
        toasts={toasts}
        onDismiss={(id) => setToasts((prev) => prev.filter((t) => t.id !== id))}
      />
    </div>
  );
}

export function DispatcherReroutingPage() {
  const [alerts, setAlerts] = useState<PreAlert[]>([]);
  const [hospitals, setHospitals] = useState<HospitalSummary[]>([]);
  const [selectedCaseId, setSelectedCaseId] = useState<string>("");
  const [events, setEvents] = useState<RerouteEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [confirmAction, setConfirmAction] = useState<{
    type: "approve" | "reject";
    event: RerouteEvent;
  } | null>(null);
  const [overrideTarget, setOverrideTarget] = useState<RerouteEvent | null>(null);
  const [overrideHospitalId, setOverrideHospitalId] = useState("");
  const [overrideReason, setOverrideReason] = useState("");

  const loadCases = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [aRes, hRes] = await Promise.all([
        alertService.listPreAlerts(),
        hospitalService.listHospitals(),
      ]);
      setAlerts(aRes.items);
      setHospitals(hRes.items);
      if (!selectedCaseId && aRes.items.length > 0) {
        setSelectedCaseId(aRes.items[0].case_id);
      }
      if (!overrideHospitalId && hRes.items.length > 0) {
        setOverrideHospitalId(hRes.items[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load rerouting cases.");
    } finally {
      setLoading(false);
    }
  }, [selectedCaseId, overrideHospitalId]);

  const loadHistory = useCallback(async (caseId: string) => {
    if (!caseId) return;
    try {
      const hist = await reroutingService.getCaseHistory(caseId);
      setEvents(hist);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load reroute history.");
    }
  }, []);

  useEffect(() => {
    void loadCases();
  }, [loadCases]);

  useEffect(() => {
    if (selectedCaseId) void loadHistory(selectedCaseId);
  }, [selectedCaseId, loadHistory]);

  const handleEvaluate = async () => {
    if (!selectedCaseId) return;
    setError(null);
    try {
      await reroutingService.evaluateCase(selectedCaseId, "Dispatcher reassessment");
      await loadHistory(selectedCaseId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reroute evaluation failed.");
    }
  };

  const executeDecision = async () => {
    if (!confirmAction) return;
    try {
      if (confirmAction.type === "approve") {
        await reroutingService.approveEvent(confirmAction.event.id);
      } else {
        await reroutingService.rejectEvent(confirmAction.event.id);
      }
      await loadHistory(selectedCaseId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Decision failed.");
    } finally {
      setConfirmAction(null);
    }
  };

  const executeOverride = async () => {
    if (!overrideTarget || !overrideHospitalId || !overrideReason.trim()) return;
    try {
      await reroutingService.manualOverride(
        overrideTarget.id,
        overrideHospitalId,
        overrideReason
      );
      setOverrideTarget(null);
      setOverrideReason("");
      await loadHistory(selectedCaseId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Manual override failed.");
    }
  };

  const uniqueCaseIds = Array.from(new Set(alerts.map((a) => a.case_id)));

  return (
    <div>
      <PageHeader
        title="Dynamic Emergency Rerouting"
        subtitle="Evaluate reassessment triggers and approve, reject, or manually override destinations."
        actions={
          <button
            type="button"
            disabled={!selectedCaseId}
            onClick={() => void handleEvaluate()}
            className="rounded-md bg-blue-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-800 disabled:opacity-50"
          >
            Evaluate Reroute
          </button>
        }
      />

      {uniqueCaseIds.length > 0 ? (
        <div className="mb-4 rounded-lg border border-slate-200 bg-white p-3">
          <label htmlFor="reroute-case" className="mr-2 text-xs font-semibold text-slate-700">
            Active Case:
          </label>
          <select
            id="reroute-case"
            value={selectedCaseId}
            onChange={(e) => setSelectedCaseId(e.target.value)}
            className="rounded border border-slate-300 px-2.5 py-1 text-xs"
          >
            {uniqueCaseIds.map((cid) => (
              <option key={cid} value={cid}>
                {cid}
              </option>
            ))}
          </select>
        </div>
      ) : null}

      {loading ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} />
      ) : events.length === 0 ? (
        <EmptyState
          title="No reroute events for this case"
          description="Click 'Evaluate Reroute' to re-run FCAW & Ranking against current readiness."
        />
      ) : (
        <div className="space-y-4">
          {events.map((ev) => (
            <div
              key={ev.id}
              className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <StatusBadge
                    label={ev.approval_status}
                    tone={
                      ev.approval_status === "APPROVED"
                        ? "green"
                        : ev.approval_status === "PENDING_APPROVAL"
                          ? "amber"
                          : "slate"
                    }
                  />
                  <span className="text-xs font-semibold text-slate-700">
                    Trigger: {ev.trigger_reason}
                  </span>
                </div>
                {ev.approval_status === "PENDING_APPROVAL" ? (
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => setConfirmAction({ type: "approve", event: ev })}
                      className="rounded bg-emerald-700 px-2.5 py-1 text-xs font-semibold text-white hover:bg-emerald-800"
                    >
                      Approve Reroute
                    </button>
                    <button
                      type="button"
                      onClick={() => setConfirmAction({ type: "reject", event: ev })}
                      className="rounded bg-red-700 px-2.5 py-1 text-xs font-semibold text-white hover:bg-red-800"
                    >
                      Reject
                    </button>
                    <button
                      type="button"
                      onClick={() => setOverrideTarget(ev)}
                      className="rounded border border-slate-300 px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                    >
                      Manual Override
                    </button>
                  </div>
                ) : null}
              </div>
              <p className="mt-2 text-xs text-slate-700">{ev.explanation}</p>
            </div>
          ))}
        </div>
      )}

      <ConfirmDialog
        open={confirmAction !== null}
        title={
          confirmAction?.type === "approve"
            ? "Approve Dynamic Rerouting"
            : "Reject Dynamic Rerouting"
        }
        message={
          confirmAction?.type === "approve"
            ? "Approving will divert the previous hospital and send a pre-alert to the newly proposed hospital."
            : "Rejecting will keep the ambulance on its current destination."
        }
        confirmLabel={confirmAction?.type === "approve" ? "Approve" : "Reject"}
        onConfirm={() => void executeDecision()}
        onCancel={() => setConfirmAction(null)}
      />

      {overrideTarget ? (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
        >
          <div className="w-full max-w-md rounded-lg bg-white p-6 shadow-xl">
            <h2 className="text-base font-bold text-slate-900">Manual Hospital Override</h2>
            <div className="mt-3 space-y-3">
              <select
                aria-label="Override hospital"
                value={overrideHospitalId}
                onChange={(e) => setOverrideHospitalId(e.target.value)}
                className="w-full rounded border border-slate-300 px-2.5 py-1.5 text-sm"
              >
                {hospitals.map((h) => (
                  <option key={h.id} value={h.id}>
                    {h.name} ({h.zone})
                  </option>
                ))}
              </select>
              <textarea
                aria-label="Override reason"
                rows={3}
                value={overrideReason}
                onChange={(e) => setOverrideReason(e.target.value)}
                placeholder="Enter dispatcher override justification (min 5 chars)..."
                className="w-full rounded border border-slate-300 p-2 text-sm"
              />
            </div>
            <div className="mt-4 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setOverrideTarget(null)}
                className="rounded border border-slate-300 px-3 py-1.5 text-xs font-semibold"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void executeOverride()}
                className="rounded bg-blue-700 px-3 py-1.5 text-xs font-semibold text-white"
              >
                Confirm Override
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

export function DispatcherRoutesPage() {
  const [hospitals, setHospitals] = useState<HospitalSummary[]>([]);
  const [routes, setRoutes] = useState<RouteEstimate[]>([]);
  const [weatherInfo, setWeatherInfo] = useState<{ src: string; risk: string }>({
    src: "UNKNOWN",
    risk: "UNKNOWN",
  });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadRoutes = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [hRes, rRes] = await Promise.all([
        hospitalService.listHospitals(),
        routingService.assessHospitals(19.0178, 72.8478, true),
      ]);
      setHospitals(hRes.items);
      setRoutes(rRes.routes);
      setWeatherInfo({ src: rRes.weather_source, risk: rRes.weather_risk_level });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load routes.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadRoutes();
  }, [loadRoutes]);

  return (
    <div>
      <PageHeader
        title="Route & Weather Monitoring"
        subtitle="OSRM road routes and Open-Meteo rainfall corridor heuristics."
        actions={
          <button
            type="button"
            onClick={() => void loadRoutes()}
            className="rounded-md bg-blue-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-800"
          >
            Recompute Routes
          </button>
        }
      />
      {loading ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} onRetry={loadRoutes} />
      ) : (
        <div className="space-y-6">
          <MumbaiOperationsMap
            hospitals={hospitals}
            routes={routes}
            pickups={[{ id: "origin", label: "Dadar Origin", lat: 19.0178, lon: 72.8478 }]}
          />
          <RoutingPanel
            route={routes[0] ?? null}
            weatherSource={weatherInfo.src}
            weatherRiskLevel={weatherInfo.risk}
          />
        </div>
      )}
    </div>
  );
}
