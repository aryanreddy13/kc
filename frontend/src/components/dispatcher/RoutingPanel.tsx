import { StatusBadge } from "../ui/CommonUI";
import type { RouteEstimate } from "../../types/api";

export function RoutingPanel({
  route,
  weatherSource,
  weatherRiskLevel,
}: {
  route: RouteEstimate | null;
  weatherSource?: string;
  weatherRiskLevel?: string;
}) {
  if (!route) {
    return (
      <div className="rounded-lg border border-dashed border-slate-300 bg-white p-4 text-xs text-slate-500">
        Run routing assessment for a pickup location to inspect OSRM distance, baseline duration, and weather/flood penalties.
      </div>
    );
  }

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3">
        <h3 className="text-sm font-bold text-slate-900">
          Route & Weather-Adjusted ETA
        </h3>
        <div className="flex flex-wrap gap-1.5">
          <StatusBadge
            label={route.routing_source}
            tone={route.is_routing_fallback ? "amber" : "blue"}
          />
          <StatusBadge
            label={`Weather: ${weatherRiskLevel ?? route.weather_risk_level}`}
            tone={
              route.weather_risk_level === "SEVERE" || route.weather_risk_level === "HIGH"
                ? "red"
                : route.weather_risk_level === "MODERATE"
                  ? "amber"
                  : "green"
            }
          />
        </div>
      </div>

      <div className="mt-3 grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
        <div>
          <p className="text-slate-500">Distance</p>
          <p className="font-bold text-slate-900">
            {(route.distance_meters / 1000).toFixed(2)} km
          </p>
        </div>
        <div>
          <p className="text-slate-500">Baseline OSRM</p>
          <p className="font-bold text-slate-900">
            {route.baseline_eta_minutes.toFixed(1)} min
          </p>
        </div>
        <div>
          <p className="text-slate-500">Rainfall Penalty</p>
          <p className="font-bold text-amber-700">
            +{route.weather_penalty_minutes.toFixed(1)} min
          </p>
        </div>
        <div>
          <p className="text-slate-500">Adjusted ETA</p>
          <p className="font-bold text-blue-700">
            {route.adjusted_eta_minutes.toFixed(1)} min
          </p>
        </div>
      </div>

      {route.flood_corridors_crossed.length > 0 ? (
        <div className="mt-3 rounded border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-900">
          <strong>Flood Corridors Crossed:</strong>{" "}
          {route.flood_corridors_crossed.join(", ")}
        </div>
      ) : null}

      <div className="mt-3 space-y-1 text-[11px] text-slate-500">
        <p>Weather source: {weatherSource ?? route.weather_source}</p>
        <p>{route.traffic_awareness_note}</p>
        <p>{route.flood_heuristic_note}</p>
      </div>
    </div>
  );
}
