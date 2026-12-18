import { CircleMarker, MapContainer, Polyline, Popup, TileLayer } from "react-leaflet";
import { ErrorState, LoadingState } from "../ui/CommonUI";
import type { HospitalSummary, RouteEstimate } from "../../types/api";

const MUMBAI_CENTER: [number, number] = [19.076, 72.8777];

export type HospitalVisualState =
  | "READY"
  | "LIMITED"
  | "UNAVAILABLE"
  | "UNVERIFIED"
  | "STALE";

export function classifyHospitalMapState(h: HospitalSummary): HospitalVisualState {
  const r = h.readiness;
  if (!r || r.data_freshness === "STALE") return "STALE";
  if (h.ed_status === "CLOSED" || r.confirmation_status === "DIVERTING") {
    return "UNAVAILABLE";
  }
  if (r.confirmation_status === "UNCONFIRMED") return "UNVERIFIED";
  if (h.ed_status === "LIMITED" || r.available_icu_beds === 0) return "LIMITED";
  return "READY";
}

const STATE_COLORS: Record<HospitalVisualState, { stroke: string; fill: string }> = {
  READY: { stroke: "#047857", fill: "#10b981" },
  LIMITED: { stroke: "#b45309", fill: "#f59e0b" },
  UNAVAILABLE: { stroke: "#b91c1c", fill: "#ef4444" },
  UNVERIFIED: { stroke: "#475569", fill: "#94a3b8" },
  STALE: { stroke: "#7e22ce", fill: "#a855f7" },
};

export interface PickupMarker {
  id: string;
  label: string;
  lat: number;
  lon: number;
}

export function MumbaiOperationsMap({
  hospitals = [],
  pickups = [],
  routes = [],
  selectedHospitalId,
  onSelectHospital,
  onSelectPickup,
  loading = false,
  error = null,
  heightClass = "h-80",
}: {
  hospitals?: HospitalSummary[];
  pickups?: PickupMarker[];
  routes?: RouteEstimate[];
  selectedHospitalId?: string | null;
  onSelectHospital?: (hospital: HospitalSummary) => void;
  onSelectPickup?: (pickup: PickupMarker) => void;
  loading?: boolean;
  error?: string | null;
  heightClass?: string;
}) {
  if (loading) return <LoadingState message="Loading Mumbai operations map..." />;
  if (error) return <ErrorState message={error} />;

  return (
    <div className="space-y-2">
      <div
        className={`overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm ${heightClass}`}
      >
        <MapContainer
          center={MUMBAI_CENTER}
          zoom={11}
          className="h-full w-full"
          scrollWheelZoom={false}
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />

          {hospitals.map((h) => {
            const state = classifyHospitalMapState(h);
            const colors = STATE_COLORS[state];
            const isSelected = h.id === selectedHospitalId;
            return (
              <CircleMarker
                key={h.id}
                center={[h.latitude, h.longitude]}
                radius={isSelected ? 11 : 7}
                eventHandlers={{
                  click: () => onSelectHospital?.(h),
                }}
                pathOptions={{
                  color: isSelected ? "#1d4ed8" : colors.stroke,
                  fillColor: colors.fill,
                  fillOpacity: 0.9,
                  weight: isSelected ? 4 : 2,
                }}
              >
                <Popup>
                  <div className="text-xs">
                    <p className="font-bold">{h.name}</p>
                    <p>
                      {h.zone} · State: <strong>{state}</strong>
                    </p>
                    <p>
                      ICU: {h.readiness?.available_icu_beds ?? "?"}/{h.total_icu_beds} ·
                      ED: {h.readiness?.available_emergency_beds ?? "?"}/
                      {h.total_emergency_beds}
                    </p>
                    <p>
                      Source: {h.readiness?.data_source ?? "UNKNOWN"} (
                      {h.readiness?.data_freshness ?? "UNKNOWN"})
                    </p>
                  </div>
                </Popup>
              </CircleMarker>
            );
          })}

          {pickups.map((p) => (
            <CircleMarker
              key={p.id}
              center={[p.lat, p.lon]}
              radius={8}
              eventHandlers={{
                click: () => onSelectPickup?.(p),
              }}
              pathOptions={{
                color: "#991b1b",
                fillColor: "#dc2626",
                fillOpacity: 0.95,
                weight: 2,
              }}
            >
              <Popup>
                <div className="text-xs font-semibold">Pickup: {p.label}</div>
              </Popup>
            </CircleMarker>
          ))}

          {routes.map((r) => {
            if (!r.route_geojson?.coordinates?.length) return null;
            const positions: [number, number][] = r.route_geojson.coordinates.map(
              ([lon, lat]) => [lat, lon]
            );
            return (
              <Polyline
                key={r.id}
                positions={positions}
                pathOptions={{
                  color: r.is_routing_fallback ? "#d97706" : "#2563eb",
                  dashArray: r.is_routing_fallback ? "6 6" : undefined,
                  weight: 4,
                }}
              >
                <Popup>
                  <div className="text-xs">
                    <p className="font-semibold">
                      {(r.distance_meters / 1000).toFixed(1)} km ·{" "}
                      {r.adjusted_eta_minutes.toFixed(1)} min ETA
                    </p>
                    <p>Source: {r.routing_source}</p>
                  </div>
                </Popup>
              </Polyline>
            );
          })}
        </MapContainer>
      </div>

      {/* Map Legend */}
      <div
        aria-label="Map legend"
        className="flex flex-wrap items-center gap-4 rounded-md border border-slate-200 bg-white px-3 py-2 text-xs text-slate-700"
      >
        <span className="font-semibold text-slate-900">Legend:</span>
        {(["READY", "LIMITED", "UNAVAILABLE", "UNVERIFIED", "STALE"] as HospitalVisualState[]).map(
          (st) => (
            <span key={st} className="inline-flex items-center gap-1.5">
              <span
                className="inline-block h-2.5 w-2.5 rounded-full"
                style={{ backgroundColor: STATE_COLORS[st].fill }}
              />
              {st}
            </span>
          )
        )}
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-2.5 rounded-full bg-red-600" />
          Emergency Pickup
        </span>
      </div>
    </div>
  );
}
