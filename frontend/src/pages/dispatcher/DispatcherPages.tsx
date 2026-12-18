import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  MetricCard,
  PageHeader,
  ProvenanceBadge,
  StatusBadge,
} from "../../components/ui/CommonUI";
import { DataTable, SearchFilterBar } from "../../components/ui/DataWidgets";
import { MumbaiOperationsMap, type PickupMarker } from "../../components/map/MumbaiOperationsMap";
import { HospitalDetailDrawer } from "../../components/dispatcher/HospitalDetailDrawer";
import {
  alertService,
  hospitalService,
  patientService,
} from "../../services/domainServices";
import type { HospitalSummary, PatientProfile, PreAlert } from "../../types/api";

export function DispatcherOverviewPage() {
  const [hospitals, setHospitals] = useState<HospitalSummary[]>([]);
  const [alerts, setAlerts] = useState<PreAlert[]>([]);
  const [profiles, setProfiles] = useState<PatientProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [selectedHospital, setSelectedHospital] = useState<HospitalSummary | null>(null);
  const [pollSeconds, setPollSeconds] = useState<number>(0);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [hospRes, alertRes, patRes] = await Promise.all([
        hospitalService.listHospitals(),
        alertService.listPreAlerts(),
        patientService.listProfiles(),
      ]);
      setHospitals(hospRes.items);
      setAlerts(alertRes.items);
      setProfiles(patRes.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dispatcher data.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  useEffect(() => {
    if (pollSeconds <= 0) return;
    const timer = setInterval(() => {
      void loadData();
    }, pollSeconds * 1000);
    return () => clearInterval(timer);
  }, [pollSeconds, loadData]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return hospitals;
    return hospitals.filter(
      (h) =>
        h.name.toLowerCase().includes(q) ||
        h.zone.toLowerCase().includes(q) ||
        h.hospital_code.toLowerCase().includes(q)
    );
  }, [hospitals, search]);

  const availableHospitals = hospitals.filter((h) => h.ed_status !== "CLOSED").length;
  const icuHospitals = hospitals.filter(
    (h) => (h.readiness?.available_icu_beds ?? 0) > 0
  ).length;
  const pendingAcks = alerts.filter((a) => a.status === "PENDING").length;
  const activeJourneys = alerts.filter(
    (a) => a.status === "PENDING" || a.status === "ACKNOWLEDGED"
  ).length;
  const criticalAlerts = alerts.filter((a) => a.priority === "CRITICAL").length;

  const pickups: PickupMarker[] = alerts
    .filter((a) => {
      const loc = (a.payload_snapshot?.ambulance as Record<string, unknown> | undefined)
        ?.pickup_location as { lat?: number; lon?: number } | undefined;
      return typeof loc?.lat === "number" && typeof loc?.lon === "number";
    })
    .map((a) => {
      const amb = a.payload_snapshot.ambulance as {
        ambulance_ref?: string;
        pickup_location: { lat: number; lon: number };
      };
      return {
        id: a.id,
        label: amb.ambulance_ref ?? a.case_id.slice(0, 8),
        lat: amb.pickup_location.lat,
        lon: amb.pickup_location.lon,
      };
    });

  return (
    <div>
      <PageHeader
        title="Dispatcher Command Overview"
        subtitle="Mumbai emergency coordination — readiness, active cases, and provenance."
        actions={
          <div className="flex items-center gap-2">
            <label htmlFor="poll-interval" className="text-xs text-slate-600">
              Auto-refresh:
            </label>
            <select
              id="poll-interval"
              value={pollSeconds}
              onChange={(e) => setPollSeconds(Number(e.target.value))}
              className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
            >
              <option value={0}>Off</option>
              <option value={15}>15s</option>
              <option value={30}>30s</option>
              <option value={60}>60s</option>
            </select>
            <button
              type="button"
              onClick={() => void loadData()}
              className="rounded-md bg-blue-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-800"
            >
              Refresh
            </button>
          </div>
        }
      />

      <div className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        <MetricCard
          title="Emergency Profiles"
          value={profiles.length}
          subtitle="Includes simulated demo cases"
          tone="blue"
        />
        <MetricCard title="Available Hospitals" value={availableHospitals} tone="green" />
        <MetricCard title="ICU Available" value={icuHospitals} tone="green" />
        <MetricCard title="Pending Acks" value={pendingAcks} tone="amber" />
        <MetricCard title="Active Journeys" value={activeJourneys} tone="blue" />
        <MetricCard title="Critical Alerts" value={criticalAlerts} tone="red" />
      </div>

      {loading ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} onRetry={loadData} />
      ) : (
        <div className="space-y-6">
          <MumbaiOperationsMap
            hospitals={filtered}
            pickups={pickups}
            selectedHospitalId={selectedHospital?.id}
            onSelectHospital={(h) => setSelectedHospital(h)}
          />

          <SearchFilterBar
            searchValue={search}
            onSearchChange={setSearch}
            searchPlaceholder="Filter hospitals by name, code, or Mumbai zone..."
          />

          {filtered.length === 0 ? (
            <EmptyState
              title="No matching hospitals"
              description="Adjust your search filter to view Mumbai hospitals."
            />
          ) : (
            <DataTable
              rowKey={(h) => h.id}
              rows={filtered}
              columns={[
                {
                  key: "name",
                  header: "Hospital",
                  render: (h) => (
                    <button
                      type="button"
                      onClick={() => setSelectedHospital(h)}
                      className="font-semibold text-blue-700 hover:underline"
                    >
                      {h.name}
                    </button>
                  ),
                },
                { key: "zone", header: "Zone", render: (h) => h.zone },
                {
                  key: "ed",
                  header: "ED Status",
                  render: (h) => (
                    <StatusBadge
                      label={h.ed_status}
                      tone={
                        h.ed_status === "OPEN"
                          ? "green"
                          : h.ed_status === "LIMITED"
                            ? "amber"
                            : "red"
                      }
                    />
                  ),
                },
                {
                  key: "beds",
                  header: "ICU / ED Avail",
                  render: (h) =>
                    h.readiness
                      ? `${h.readiness.available_icu_beds}/${h.total_icu_beds} ICU · ${h.readiness.available_emergency_beds}/${h.total_emergency_beds} ED`
                      : "UNKNOWN",
                },
                {
                  key: "provenance",
                  header: "Data Provenance",
                  render: (h) => (
                    <ProvenanceBadge
                      source={h.readiness?.data_source}
                      freshness={h.readiness?.data_freshness}
                    />
                  ),
                },
              ]}
            />
          )}
        </div>
      )}

      <HospitalDetailDrawer
        hospital={selectedHospital}
        onClose={() => setSelectedHospital(null)}
      />
    </div>
  );
}

const EMERGENCY_CATEGORIES = [
  "CARDIAC_EMERGENCY",
  "STROKE",
  "MAJOR_TRAUMA",
  "ROAD_TRAFFIC_ACCIDENT",
  "RESPIRATORY_EMERGENCY",
  "OBSTETRIC_EMERGENCY",
  "PEDIATRIC_EMERGENCY",
  "BURNS",
  "SEVERE_INFECTION_SEPSIS",
  "GENERAL_MEDICAL_EMERGENCY",
];

export function DispatcherCasesPage() {
  const navigate = useNavigate();
  const [profiles, setProfiles] = useState<PatientProfile[]>([]);
  const [alerts, setAlerts] = useState<PreAlert[]>([]);
  const [hospitals, setHospitals] = useState<HospitalSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [severityFilter, setSeverityFilter] = useState("");
  const [showCreate, setShowCreate] = useState(false);

  const [newCode, setNewCode] = useState(`PAT-DISP-${Math.floor(100 + Math.random() * 899)}`);
  const [newCategory, setNewCategory] = useState("CARDIAC_EMERGENCY");
  const [newSeverity, setNewSeverity] = useState("CRITICAL");
  const [newComplaint, setNewComplaint] = useState("");
  const [creating, setCreating] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [pRes, aRes, hRes] = await Promise.all([
        patientService.listProfiles(),
        alertService.listPreAlerts(),
        hospitalService.listHospitals(),
      ]);
      setProfiles(pRes.items);
      setAlerts(aRes.items);
      setHospitals(hRes.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load emergency cases.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    setError(null);
    try {
      await patientService.createProfile({
        profile_code: newCode,
        emergency_category: newCategory,
        severity: newSeverity,
        chief_complaint: newComplaint,
        data_source: "MANUAL",
      });
      setShowCreate(false);
      setNewComplaint("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create emergency profile.");
    } finally {
      setCreating(false);
    }
  };

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return profiles.filter((p) => {
      if (categoryFilter && p.emergency_category !== categoryFilter) return false;
      if (severityFilter && p.severity !== severityFilter) return false;
      if (!q) return true;
      return (
        p.profile_code.toLowerCase().includes(q) ||
        p.chief_complaint.toLowerCase().includes(q)
      );
    });
  }, [profiles, search, categoryFilter, severityFilter]);

  const hospitalNameById = useMemo(() => {
    const map = new Map<string, string>();
    for (const h of hospitals) map.set(h.id, h.name);
    return map;
  }, [hospitals]);

  const alertByCasePatient = useMemo(() => {
    const map = new Map<string, PreAlert>();
    for (const a of alerts) {
      const pat = a.payload_snapshot?.patient as { case_ref?: string } | undefined;
      if (pat?.case_ref) map.set(pat.case_ref, a);
    }
    return map;
  }, [alerts]);

  return (
    <div>
      <PageHeader
        title="Emergency Case Management"
        subtitle="Create, filter, and route emergency patient profiles to Smart Hospital Matching."
        actions={
          <button
            type="button"
            onClick={() => setShowCreate((s) => !s)}
            className="rounded-md bg-blue-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-800"
          >
            {showCreate ? "Close Form" : "New Emergency Case"}
          </button>
        }
      />

      {showCreate ? (
        <form
          onSubmit={handleCreate}
          className="mb-6 grid grid-cols-1 gap-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm sm:grid-cols-2"
        >
          <div>
            <label htmlFor="case-code" className="block text-xs font-semibold text-slate-700">
              Case / Profile Code
            </label>
            <input
              id="case-code"
              required
              value={newCode}
              onChange={(e) => setNewCode(e.target.value)}
              className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-sm"
            />
          </div>
          <div>
            <label htmlFor="case-cat" className="block text-xs font-semibold text-slate-700">
              Emergency Category
            </label>
            <select
              id="case-cat"
              value={newCategory}
              onChange={(e) => setNewCategory(e.target.value)}
              className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-sm"
            >
              {EMERGENCY_CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="case-sev" className="block text-xs font-semibold text-slate-700">
              Severity
            </label>
            <select
              id="case-sev"
              value={newSeverity}
              onChange={(e) => setNewSeverity(e.target.value)}
              className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-sm"
            >
              <option value="CRITICAL">CRITICAL</option>
              <option value="HIGH">HIGH</option>
              <option value="MODERATE">MODERATE</option>
              <option value="LOW">LOW</option>
              <option value="UNKNOWN">UNKNOWN</option>
            </select>
          </div>
          <div>
            <label htmlFor="case-comp" className="block text-xs font-semibold text-slate-700">
              Chief Complaint
            </label>
            <input
              id="case-comp"
              required
              minLength={3}
              value={newComplaint}
              onChange={(e) => setNewComplaint(e.target.value)}
              placeholder="e.g. Severe chest pain"
              className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-sm"
            />
          </div>
          <div className="sm:col-span-2">
            <button
              type="submit"
              disabled={creating}
              className="rounded-md bg-emerald-700 px-4 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800"
            >
              {creating ? "Creating..." : "Create Emergency Profile"}
            </button>
          </div>
        </form>
      ) : null}

      <SearchFilterBar
        searchValue={search}
        onSearchChange={setSearch}
        searchPlaceholder="Search by case code or complaint..."
      >
        <select
          aria-label="Filter by emergency category"
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          className="rounded border border-slate-300 px-2.5 py-1.5 text-xs"
        >
          <option value="">All Categories</option>
          {EMERGENCY_CATEGORIES.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        <select
          aria-label="Filter by severity"
          value={severityFilter}
          onChange={(e) => setSeverityFilter(e.target.value)}
          className="rounded border border-slate-300 px-2.5 py-1.5 text-xs"
        >
          <option value="">All Severities</option>
          <option value="CRITICAL">CRITICAL</option>
          <option value="HIGH">HIGH</option>
          <option value="MODERATE">MODERATE</option>
          <option value="LOW">LOW</option>
          <option value="UNKNOWN">UNKNOWN</option>
        </select>
      </SearchFilterBar>

      {loading ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : filtered.length === 0 ? (
        <EmptyState title="No matching emergency cases" />
      ) : (
        <DataTable
          rowKey={(p) => p.id}
          rows={filtered}
          columns={[
            { key: "code", header: "Case ID", render: (p) => p.profile_code },
            { key: "cat", header: "Category", render: (p) => p.emergency_category },
            {
              key: "sev",
              header: "Severity",
              render: (p) => (
                <StatusBadge
                  label={p.severity}
                  tone={p.severity === "CRITICAL" ? "red" : "amber"}
                />
              ),
            },
            {
              key: "status",
              header: "Patient Status",
              render: (p) => (
                <div className="space-y-0.5">
                  <span>{p.verification_status}</span>
                  {p.validation_warnings.length > 0 ? (
                    <p className="text-[11px] text-amber-700">
                      {p.validation_warnings[0]}
                    </p>
                  ) : null}
                </div>
              ),
            },
            {
              key: "assigned",
              header: "Assigned Hospital",
              render: (p) => {
                const a = alertByCasePatient.get(p.profile_code);
                return a
                  ? hospitalNameById.get(a.hospital_id) ?? a.hospital_id.slice(0, 8)
                  : "Unassigned";
              },
            },
            {
              key: "created",
              header: "Created",
              render: (p) => new Date(p.created_at).toLocaleString(),
            },
            {
              key: "actions",
              header: "Action",
              render: (p) => (
                <button
                  type="button"
                  onClick={() => navigate(`/dispatcher/matching?profileId=${p.id}`)}
                  className="rounded bg-blue-700 px-2.5 py-1 text-xs font-semibold text-white hover:bg-blue-800"
                >
                  Match Hospitals
                </button>
              ),
            },
          ]}
        />
      )}
    </div>
  );
}
