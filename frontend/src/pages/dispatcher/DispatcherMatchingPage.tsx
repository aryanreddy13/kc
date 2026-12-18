import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  ProvenanceBadge,
  StatusBadge,
} from "../../components/ui/CommonUI";
import { ConfirmDialog, ToastContainer, type ToastMessage } from "../../components/ui/DataWidgets";
import { RoutingPanel } from "../../components/dispatcher/RoutingPanel";
import {
  alertService,
  matchingService,
  patientService,
  routingService,
} from "../../services/domainServices";
import type {
  BatchRoutingResponse,
  HospitalRankingResponse,
  PatientProfile,
  RankedHospitalEntry,
} from "../../types/api";

export function DispatcherMatchingPage() {
  const [searchParams] = useSearchParams();
  const [profiles, setProfiles] = useState<PatientProfile[]>([]);
  const [selectedProfileId, setSelectedProfileId] = useState<string>(
    searchParams.get("profileId") ?? ""
  );
  const [pickupLat, setPickupLat] = useState("19.0178");
  const [pickupLon, setPickupLon] = useState("72.8478");

  const [routingData, setRoutingData] = useState<BatchRoutingResponse | null>(null);
  const [ranking, setRanking] = useState<HospitalRankingResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dispatchTarget, setDispatchTarget] = useState<RankedHospitalEntry | null>(null);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  useEffect(() => {
    patientService
      .listProfiles()
      .then((res) => {
        setProfiles(res.items);
        if (!selectedProfileId && res.items.length > 0) {
          setSelectedProfileId(res.items[0].id);
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load profiles."));
  }, [selectedProfileId]);

  const runMatchingPipeline = async () => {
    if (!selectedProfileId) return;
    setLoading(true);
    setError(null);
    try {
      const batchRoute = await routingService.assessHospitals(
        Number(pickupLat),
        Number(pickupLon),
        true
      );
      setRoutingData(batchRoute);

      const assessment = await matchingService.assessHospitals(
        selectedProfileId,
        batchRoute.eta_minutes_by_hospital
      );
      const ranked = await matchingService.rankAssessment(assessment.id);
      setRanking(ranked);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Matching pipeline failed.");
    } finally {
      setLoading(false);
    }
  };

  const confirmDispatchPreAlert = async () => {
    if (!dispatchTarget || !selectedProfileId) return;
    const targetRoute = routingData?.routes.find(
      (r) => r.hospital_id === dispatchTarget.hospital_id
    );
    try {
      const created = await alertService.createPreAlert({
        patient_profile_id: selectedProfileId,
        hospital_id: dispatchTarget.hospital_id,
        pickup_lat: Number(pickupLat),
        pickup_lon: Number(pickupLon),
        priority: "HIGH",
        estimated_arrival_minutes: dispatchTarget.eta_minutes,
        route_distance_meters: targetRoute?.distance_meters ?? null,
        eta_provenance: targetRoute?.routing_source ?? "Not supplied",
        suitability_score: dispatchTarget.overall_score,
        eligibility_status: dispatchTarget.eligibility_status,
        selection_reasons: [dispatchTarget.explanation.explanation_text],
        auto_send: true,
      });
      setToasts((prev) => [
        ...prev,
        {
          id: created.id,
          tone: "success",
          text: `Pre-alert created for ${dispatchTarget.hospital_name} (${created.delivery_status})`,
        },
      ]);
    } catch (err) {
      setToasts((prev) => [
        ...prev,
        {
          id: String(Date.now()),
          tone: "error",
          text: err instanceof Error ? err.message : "Failed to dispatch pre-alert.",
        },
      ]);
    } finally {
      setDispatchTarget(null);
    }
  };

  const bestRoute =
    routingData?.routes.find(
      (r) => r.hospital_id === ranking?.summary.best_hospital_id
    ) ?? null;

  const renderGroup = (
    title: string,
    entries: RankedHospitalEntry[],
    allowDispatch: boolean
  ) => (
    <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <h3 className="text-sm font-bold text-slate-900">
        {title} ({entries.length})
      </h3>
      {entries.length === 0 ? (
        <p className="mt-2 text-xs text-slate-500">None in this group.</p>
      ) : (
        <div className="mt-3 space-y-3">
          {entries.map((e) => (
            <div
              key={e.hospital_id}
              className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  {e.rank !== null ? (
                    <StatusBadge label={`Rank #${e.rank}`} tone="blue" />
                  ) : null}
                  <span className="font-bold text-slate-900">{e.hospital_name}</span>
                  <StatusBadge
                    label={e.eligibility_status}
                    tone={
                      e.eligibility_status === "ELIGIBLE"
                        ? "green"
                        : e.eligibility_status === "UNVERIFIED"
                          ? "amber"
                          : "red"
                    }
                  />
                  <ProvenanceBadge
                    source={e.data_source}
                    freshness={e.data_freshness}
                  />
                </div>
                <div className="flex items-center gap-3">
                  {e.overall_score !== null ? (
                    <span className="font-bold text-blue-700">
                      Score: {e.overall_score}/100
                    </span>
                  ) : null}
                  {e.eta_minutes !== null ? (
                    <span className="font-semibold text-slate-700">
                      ETA: {e.eta_minutes.toFixed(1)} min
                    </span>
                  ) : null}
                  {allowDispatch ? (
                    <button
                      type="button"
                      onClick={() => setDispatchTarget(e)}
                      className="rounded bg-emerald-700 px-2.5 py-1 font-semibold text-white hover:bg-emerald-800"
                    >
                      Send Pre-Alert
                    </button>
                  ) : null}
                </div>
              </div>
              <p className="mt-2 text-slate-700">{e.explanation.explanation_text}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );

  return (
    <div>
      <PageHeader
        title="Smart Hospital Matching & Explainable Ranking"
        subtitle="Runs Stage 6 Routing + Stage 4 FCAW Assessment + Stage 5 Explainable Ranking."
      />

      <div className="mb-6 grid grid-cols-1 gap-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm sm:grid-cols-4">
        <div className="sm:col-span-2">
          <label htmlFor="match-profile" className="block text-xs font-semibold text-slate-700">
            Patient Emergency Profile
          </label>
          <select
            id="match-profile"
            value={selectedProfileId}
            onChange={(e) => setSelectedProfileId(e.target.value)}
            className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-sm"
          >
            {profiles.map((p) => (
              <option key={p.id} value={p.id}>
                {p.profile_code} — {p.emergency_category} ({p.severity})
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="pickup-lat" className="block text-xs font-semibold text-slate-700">
            Pickup Lat
          </label>
          <input
            id="pickup-lat"
            value={pickupLat}
            onChange={(e) => setPickupLat(e.target.value)}
            className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-sm"
          />
        </div>
        <div>
          <label htmlFor="pickup-lon" className="block text-xs font-semibold text-slate-700">
            Pickup Lon
          </label>
          <input
            id="pickup-lon"
            value={pickupLon}
            onChange={(e) => setPickupLon(e.target.value)}
            className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-sm"
          />
        </div>
        <div className="sm:col-span-4">
          <button
            type="button"
            disabled={loading || !selectedProfileId}
            onClick={() => void runMatchingPipeline()}
            className="rounded-md bg-blue-700 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-800 disabled:opacity-60"
          >
            {loading ? "Evaluating..." : "Assess Routes & Rank Hospitals"}
          </button>
        </div>
      </div>

      {loading ? (
        <LoadingState message="Calculating OSRM routes, FCAW scores, and explainable rankings..." />
      ) : error ? (
        <ErrorState message={error} onRetry={runMatchingPipeline} />
      ) : !ranking ? (
        <EmptyState
          title="No ranking generated yet"
          description="Select an emergency profile and click 'Assess Routes & Rank Hospitals'."
        />
      ) : (
        <div className="space-y-6">
          <div className="rounded-lg border border-blue-200 bg-blue-50 p-4 text-sm text-blue-950">
            <p className="font-bold">{ranking.summary.recommendation_message}</p>
            <p className="mt-1 text-xs">{ranking.disclaimer}</p>
          </div>

          <RoutingPanel
            route={bestRoute}
            weatherSource={routingData?.weather_source}
            weatherRiskLevel={routingData?.weather_risk_level}
          />

          {renderGroup("ELIGIBLE_COMPLETE (Ranked)", ranking.ranked_eligible_complete, true)}
          {renderGroup("ELIGIBLE_INCOMPLETE (Unranked)", ranking.eligible_incomplete, false)}
          {renderGroup("UNVERIFIED (Never Recommended)", ranking.unverified_hospitals, false)}
          {renderGroup("INELIGIBLE (Never Recommended)", ranking.ineligible_hospitals, false)}
        </div>
      )}

      <ConfirmDialog
        open={dispatchTarget !== null}
        title="Confirm Hospital Pre-Alert Dispatch"
        message={
          dispatchTarget
            ? `Send emergency pre-alert to ${dispatchTarget.hospital_name} (FCAW Score: ${dispatchTarget.overall_score ?? "N/A"})?`
            : ""
        }
        confirmLabel="Dispatch Pre-Alert"
        onConfirm={() => void confirmDispatchPreAlert()}
        onCancel={() => setDispatchTarget(null)}
      />

      <ToastContainer
        toasts={toasts}
        onDismiss={(id) => setToasts((prev) => prev.filter((t) => t.id !== id))}
      />
    </div>
  );
}
