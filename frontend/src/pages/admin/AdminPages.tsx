import { useCallback, useEffect, useState } from "react";
import {
  ErrorState,
  LoadingState,
  MetricCard,
  PageHeader,
  ProvenanceBadge,
  StatusBadge,
} from "../../components/ui/CommonUI";
import { DataTable } from "../../components/ui/DataWidgets";
import { hospitalService, systemService } from "../../services/domainServices";
import type { HealthStatus, HospitalSummary } from "../../types/api";

export function AdminOverviewPage() {
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [hospitals, setHospitals] = useState<HospitalSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [hRes, hospRes] = await Promise.all([
        systemService.getHealth(),
        hospitalService.listHospitals(),
      ]);
      setHealth(hRes);
      setHospitals(hospRes.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load admin overview.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div>
      <PageHeader
        title="Administrative Overview"
        subtitle="System health, hospital registry, and simulation controls."
      />
      {loading ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <MetricCard
              title="Backend Status"
              value={health?.status.toUpperCase() ?? "UNKNOWN"}
              subtitle={health?.stage}
              tone="green"
            />
            <MetricCard title="Registered Hospitals" value={hospitals.length} tone="blue" />
            <MetricCard
              title="User & Role Store"
              value="JWT Stateless"
              subtitle="Backend user-CRUD APIs not yet implemented"
              tone="amber"
            />
          </div>

          <DataTable
            rowKey={(h) => h.id}
            rows={hospitals}
            columns={[
              { key: "code", header: "Code", render: (h) => h.hospital_code },
              { key: "name", header: "Hospital", render: (h) => h.name },
              { key: "zone", header: "Zone", render: (h) => h.zone },
              {
                key: "prov",
                header: "Provenance",
                render: (h) => (
                  <ProvenanceBadge
                    source={h.readiness?.data_source}
                    freshness={h.readiness?.data_freshness}
                  />
                ),
              },
            ]}
          />
        </div>
      )}
    </div>
  );
}

export function AdminSystemPage() {
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  const handleSimulate = async () => {
    setRunning(true);
    setError(null);
    try {
      const res = await systemService.runSimulation();
      setStatusMsg(res.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Simulation failed.");
    } finally {
      setRunning(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="System Monitoring & Simulation"
        subtitle="Trigger simulated Mumbai hospital readiness ticks (SIMULATED data only)."
        actions={
          <button
            type="button"
            disabled={running}
            onClick={handleSimulate}
            className="rounded-md bg-blue-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-800 disabled:opacity-60"
          >
            {running ? "Running..." : "Run Readiness Simulation"}
          </button>
        }
      />
      {error ? <ErrorState message={error} /> : null}
      {statusMsg ? (
        <div className="rounded-md border border-blue-200 bg-blue-50 p-4 text-sm text-blue-900">
          <StatusBadge label="SIMULATED" tone="amber" />{" "}
          <span className="ml-2">{statusMsg}</span>
        </div>
      ) : null}
    </div>
  );
}
