import { useCallback, useEffect, useState } from "react";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  ProvenanceBadge,
  StatusBadge,
} from "../../components/ui/CommonUI";
import { MumbaiOperationsMap } from "../../components/map/MumbaiOperationsMap";
import { RoutingPanel } from "../../components/dispatcher/RoutingPanel";
import { useAuth } from "../../context/AuthContext";
import {
  alertService,
  hospitalService,
  reroutingService,
  routingService,
} from "../../services/domainServices";
import type { HospitalSummary, PreAlert, RerouteEvent, RouteEstimate } from "../../types/api";

const CACHE_KEY_PREFIX = "singularity_ambulance_cache_";

interface CachedAmbulanceSnapshot {
  syncedAt: string;
  activeAlert: PreAlert;
  hospital: HospitalSummary | null;
  route: RouteEstimate | null;
  reroutes: RerouteEvent[];
}

export function AmbulanceDashboardPage() {
  const { user } = useAuth();
  const [activeAlert, setActiveAlert] = useState<PreAlert | null>(null);
  const [hospital, setHospital] = useState<HospitalSummary | null>(null);
  const [route, setRoute] = useState<RouteEstimate | null>(null);
  const [reroutes, setReroutes] = useState<RerouteEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshingRoute, setRefreshingRoute] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isOfflineOrStaleCache, setIsOfflineOrStaleCache] = useState(false);
  const [lastSyncedAt, setLastSyncedAt] = useState<string | null>(null);

  const cacheKey = `${CACHE_KEY_PREFIX}${user?.caseId ?? "default"}`;

  const syncAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    setIsOfflineOrStaleCache(false);
    try {
      const alertRes = await alertService.listPreAlerts();
      const alerts = alertRes.items;
      // Active destination is the latest PENDING or ACKNOWLEDGED alert (never DIVERTED/UNABLE)
      const current =
        alerts.find((a) => a.status === "ACKNOWLEDGED" || a.status === "PENDING") ??
        alerts[0] ??
        null;

      if (!current) {
        setActiveAlert(null);
        setHospital(null);
        setRoute(null);
        setReroutes([]);
        setLastSyncedAt(new Date().toISOString());
        setLoading(false);
        return;
      }

      const [hospData, rerouteHist] = await Promise.all([
        hospitalService.getHospital(current.hospital_id),
        reroutingService.getCaseHistory(current.case_id),
      ]);

      const pickup = (
        current.payload_snapshot?.ambulance as
          | { pickup_location?: { lat?: number; lon?: number } }
          | undefined
      )?.pickup_location;

      let routeData: RouteEstimate | null = null;
      if (typeof pickup?.lat === "number" && typeof pickup?.lon === "number") {
        routeData = await routingService.estimateRoute(
          pickup.lat,
          pickup.lon,
          current.hospital_id
        );
      }

      const nowIso = new Date().toISOString();
      setActiveAlert(current);
      setHospital(hospData);
      setRoute(routeData);
      setReroutes(rerouteHist);
      setLastSyncedAt(nowIso);

      const snapshot: CachedAmbulanceSnapshot = {
        syncedAt: nowIso,
        activeAlert: current,
        hospital: hospData,
        route: routeData,
        reroutes: rerouteHist,
      };
      sessionStorage.setItem(cacheKey, JSON.stringify(snapshot));
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Synchronization failed.";
      // Attempt to display cached non-sensitive operational snapshot with explicit stale warning
      const cachedRaw = sessionStorage.getItem(cacheKey);
      if (cachedRaw) {
        try {
          const cached = JSON.parse(cachedRaw) as CachedAmbulanceSnapshot;
          setActiveAlert(cached.activeAlert);
          setHospital(cached.hospital);
          setRoute(cached.route);
          setReroutes(cached.reroutes);
          setLastSyncedAt(cached.syncedAt);
          setIsOfflineOrStaleCache(true);
          setError(`Connection lost (${msg}). Showing cached data — hospital readiness may no longer be current.`);
        } catch {
          setError(msg);
        }
      } else {
        setError(msg);
      }
    } finally {
      setLoading(false);
    }
  }, [cacheKey]);

  useEffect(() => {
    void syncAll();
  }, [syncAll]);

  const handleRefreshRoute = async () => {
    if (!activeAlert || refreshingRoute) return;
    const pickup = (
      activeAlert.payload_snapshot?.ambulance as
        | { pickup_location?: { lat?: number; lon?: number } }
        | undefined
    )?.pickup_location;
    if (typeof pickup?.lat !== "number" || typeof pickup?.lon !== "number") return;

    setRefreshingRoute(true);
    try {
      const updated = await routingService.estimateRoute(
        pickup.lat,
        pickup.lon,
        activeAlert.hospital_id
      );
      setRoute(updated);
      setIsOfflineOrStaleCache(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Route refresh failed.");
    } finally {
      setRefreshingRoute(false);
    }
  };

  const pat = (activeAlert?.payload_snapshot?.patient ?? {}) as {
    case_ref?: string;
    emergency_category?: string;
    severity?: string;
    age_category?: string;
    consciousness_status?: string;
    breathing_status?: string;
    symptoms?: string[];
  };
  const prep = (activeAlert?.payload_snapshot?.hospital_preparation ?? {}) as {
    required_specialists?: string[];
    required_equipment_infrastructure?: string[];
  };
  const rec = (activeAlert?.payload_snapshot?.recommendation ?? {}) as {
    suitability_score?: number | null;
    eligibility_status?: string;
    selection_reasons?: string[];
    data_source?: string;
    data_freshness?: string;
  };
  const amb = (activeAlert?.payload_snapshot?.ambulance ?? {}) as {
    ambulance_ref?: string;
    pickup_location?: { lat: number; lon: number };
    estimated_arrival_minutes?: number;
    route_distance_meters?: number;
  };

  const pendingReroute = reroutes.find(
    (r) => r.approval_status === "PENDING_APPROVAL"
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Ambulance Crew Navigation & Case View"
        subtitle="High-contrast operational view — destination, clinical summary, and pre-alert status."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge
              label={isOfflineOrStaleCache ? "OFFLINE / CACHED" : "CONNECTED"}
              tone={isOfflineOrStaleCache ? "red" : "green"}
            />
            {lastSyncedAt ? (
              <span className="text-xs text-slate-500">
                Synced: {new Date(lastSyncedAt).toLocaleTimeString()}
              </span>
            ) : null}
            <button
              type="button"
              onClick={() => void syncAll()}
              className="min-h-10 rounded-md bg-blue-700 px-4 py-2 text-sm font-bold text-white hover:bg-blue-800"
            >
              Retry Sync
            </button>
          </div>
        }
      />

      {isOfflineOrStaleCache && error ? (
        <div
          role="alert"
          className="rounded-lg border-2 border-amber-400 bg-amber-50 p-4 text-sm font-semibold text-amber-950"
        >
          STALE CACHED DATA WARNING: {error}
        </div>
      ) : null}

      {loading ? (
        <LoadingState message="Synchronizing active emergency assignment..." />
      ) : error && !activeAlert ? (
        <ErrorState message={error} onRetry={syncAll} />
      ) : !activeAlert ? (
        <EmptyState
          title="No active emergency case assigned"
          description="Your assigned ambulance case will appear here once dispatched."
        />
      ) : (
        <>
          {/* Pending Reroute Banner (NOT yet approved!) */}
          {pendingReroute ? (
            <div
              role="status"
              className="rounded-lg border-2 border-amber-500 bg-amber-50 p-4 text-sm text-amber-950"
            >
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge label="REROUTE PROPOSED — AWAITING DISPATCHER APPROVAL" tone="amber" />
              </div>
              <p className="mt-2 font-semibold">{pendingReroute.explanation}</p>
              <p className="mt-1 text-xs">
                Continue toward your currently authorized destination unless dispatcher approves a change.
              </p>
            </div>
          ) : null}

          {/* Top Critical Cards: Destination & Pre-Alert Status */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <section className="rounded-lg border-2 border-blue-600 bg-white p-5 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-bold uppercase tracking-wider text-blue-700">
                  {activeAlert.status === "PENDING" || activeAlert.status === "ACKNOWLEDGED"
                    ? "Authorized Destination Hospital"
                    : `Destination Not Confirmed (${activeAlert.status})`}
                </span>
                <ProvenanceBadge
                  source={hospital?.readiness?.data_source ?? rec.data_source}
                  freshness={hospital?.readiness?.data_freshness ?? rec.data_freshness}
                />
              </div>
              <h2 className="mt-1 text-xl font-bold text-slate-900">
                {hospital?.name ?? "Destination Hospital"}
              </h2>
              <p className="text-xs text-slate-600">
                {hospital?.address} ({hospital?.zone})
              </p>

              <div className="mt-4 grid grid-cols-3 gap-3 rounded-md bg-slate-50 p-3 text-xs">
                <div>
                  <p className="text-slate-500">ETA</p>
                  <p className="text-base font-bold text-blue-700">
                    {route
                      ? `${route.adjusted_eta_minutes.toFixed(1)} min`
                      : amb.estimated_arrival_minutes != null
                        ? `${amb.estimated_arrival_minutes} min`
                        : "N/A"}
                  </p>
                </div>
                <div>
                  <p className="text-slate-500">ICU / ED</p>
                  <p className="text-base font-bold text-slate-900">
                    {hospital?.readiness
                      ? `${hospital.readiness.available_icu_beds} ICU · ${hospital.readiness.available_emergency_beds} ED`
                      : "UNKNOWN"}
                  </p>
                </div>
                <div>
                  <p className="text-slate-500">FCAW Score</p>
                  <p className="text-base font-bold text-slate-900">
                    {rec.suitability_score != null ? `${rec.suitability_score}/100` : "N/A"}
                  </p>
                </div>
              </div>

              <div className="mt-4 border-t border-slate-200 pt-3">
                <p className="text-xs font-bold uppercase tracking-wider text-slate-700">
                  Why this hospital?
                </p>
                <p className="mt-1 text-xs text-slate-700">
                  {rec.selection_reasons?.[0] ??
                    "Selected by dispatcher based on clinical eligibility and FCAW suitability."}
                </p>
              </div>
            </section>

            {/* Hospital Pre-Alert & Acknowledgement Status */}
            <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
                  Hospital Pre-Alert Status
                </span>
                <StatusBadge
                  label={activeAlert.status}
                  tone={
                    activeAlert.status === "ACKNOWLEDGED"
                      ? "green"
                      : activeAlert.status === "PENDING"
                        ? "amber"
                        : "red"
                  }
                />
              </div>

              <div className="mt-4 grid grid-cols-2 gap-3 text-sm">
                <div>
                  <p className="text-xs text-slate-500">Delivery</p>
                  <p className="font-bold text-slate-900">
                    {activeAlert.delivery_status} ({activeAlert.notification_mode})
                  </p>
                </div>
                <div>
                  <p className="text-xs text-slate-500">Team Preparation</p>
                  <p className="font-bold text-slate-900">
                    {activeAlert.preparation_status}
                  </p>
                </div>
              </div>

              <div className="mt-4 border-t border-slate-200 pt-3 text-xs text-slate-600">
                <p className="font-bold text-slate-800">
                  Patient Summary: {pat.case_ref ?? activeAlert.case_id.slice(0, 8)} —{" "}
                  {pat.emergency_category} ({pat.severity})
                </p>
                <p className="mt-1">
                  Vitals/Obs: Consciousness={pat.consciousness_status ?? "UNKNOWN"}, Breathing=
                  {pat.breathing_status ?? "UNKNOWN"}
                </p>
                <p className="mt-1">
                  Required Specialists/Equip:{" "}
                  {[
                    ...(prep.required_specialists ?? []),
                    ...(prep.required_equipment_infrastructure ?? []).slice(0, 3),
                  ].join(", ") || "Standard ED"}
                </p>
              </div>
            </section>
          </div>

          {/* Navigation Map & Route Panel */}
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-bold text-slate-900">Mumbai Route Navigation</h2>
              <button
                type="button"
                disabled={refreshingRoute}
                onClick={() => void handleRefreshRoute()}
                className="min-h-10 rounded-md border border-slate-300 bg-white px-4 py-2 text-xs font-bold text-slate-800 hover:bg-slate-100 disabled:opacity-50"
              >
                {refreshingRoute ? "Refreshing Route..." : "Refresh Route"}
              </button>
            </div>

            <MumbaiOperationsMap
              hospitals={hospital ? [hospital] : []}
              selectedHospitalId={hospital?.id}
              pickups={
                amb.pickup_location
                  ? [
                      {
                        id: "amb-pickup",
                        label: amb.ambulance_ref ?? "Pickup",
                        lat: amb.pickup_location.lat,
                        lon: amb.pickup_location.lon,
                      },
                    ]
                  : []
              }
              routes={route ? [route] : []}
            />

            <RoutingPanel route={route} />
          </div>
        </>
      )}
    </div>
  );
}
