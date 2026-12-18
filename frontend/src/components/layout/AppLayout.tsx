import React, { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  Building2,
  ClipboardList,
  LogOut,
  Menu,
  Navigation,
  RefreshCw,
  ShieldCheck,
  X,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { StatusBadge } from "../ui/CommonUI";
import type { UserRole } from "../../types/api";

interface NavItem {
  to: string;
  label: string;
  roles: UserRole[];
  icon: React.ReactNode;
}

const NAV_ITEMS: NavItem[] = [
  {
    to: "/dispatcher",
    label: "Dispatcher Overview",
    roles: ["DISPATCHER", "ADMIN"],
    icon: <Activity className="h-4 w-4" />,
  },
  {
    to: "/dispatcher/cases",
    label: "Emergency Cases",
    roles: ["DISPATCHER", "ADMIN"],
    icon: <ClipboardList className="h-4 w-4" />,
  },
  {
    to: "/dispatcher/matching",
    label: "Hospital Matching",
    roles: ["DISPATCHER", "ADMIN"],
    icon: <ShieldCheck className="h-4 w-4" />,
  },
  {
    to: "/dispatcher/routes",
    label: "Route Monitoring",
    roles: ["DISPATCHER", "ADMIN"],
    icon: <Navigation className="h-4 w-4" />,
  },
  {
    to: "/dispatcher/alerts",
    label: "Pre-Alert Monitoring",
    roles: ["DISPATCHER", "ADMIN"],
    icon: <AlertTriangle className="h-4 w-4" />,
  },
  {
    to: "/dispatcher/rerouting",
    label: "Rerouting Management",
    roles: ["DISPATCHER", "ADMIN"],
    icon: <RefreshCw className="h-4 w-4" />,
  },
  {
    to: "/hospital",
    label: "Hospital Dashboard",
    roles: ["HOSPITAL_STAFF", "ADMIN"],
    icon: <Building2 className="h-4 w-4" />,
  },
  {
    to: "/hospital/incoming",
    label: "Incoming Alerts",
    roles: ["HOSPITAL_STAFF", "ADMIN"],
    icon: <AlertTriangle className="h-4 w-4" />,
  },
  {
    to: "/hospital/readiness",
    label: "Hospital Readiness",
    roles: ["HOSPITAL_STAFF", "ADMIN"],
    icon: <Activity className="h-4 w-4" />,
  },
  {
    to: "/ambulance",
    label: "Ambulance Crew",
    roles: ["AMBULANCE_CREW", "ADMIN"],
    icon: <Navigation className="h-4 w-4" />,
  },
  {
    to: "/admin",
    label: "Admin Overview",
    roles: ["ADMIN"],
    icon: <ShieldCheck className="h-4 w-4" />,
  },
  {
    to: "/admin/hospitals",
    label: "Hospital Management",
    roles: ["ADMIN"],
    icon: <Building2 className="h-4 w-4" />,
  },
  {
    to: "/admin/system",
    label: "System Monitoring",
    roles: ["ADMIN"],
    icon: <Activity className="h-4 w-4" />,
  },
];

export function getVisibleNavItems(role: UserRole | undefined): NavItem[] {
  if (!role) return [];
  return NAV_ITEMS.filter((item) => item.roles.includes(role));
}

export function AppLayout() {
  const { user, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const visibleItems = getVisibleNavItems(user?.role);

  const renderLinks = (onNavigate?: () => void) => (
    <nav aria-label="Primary navigation" className="space-y-1 px-3 py-4">
      {visibleItems.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end
          onClick={onNavigate}
          className={({ isActive }) =>
            `flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
              isActive
                ? "bg-blue-600 text-white"
                : "text-slate-300 hover:bg-slate-800 hover:text-white"
            }`
          }
        >
          {item.icon}
          <span>{item.label}</span>
        </NavLink>
      ))}
    </nav>
  );

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      {/* Desktop Dark Navy Sidebar */}
      <aside className="hidden w-64 shrink-0 flex-col bg-slate-900 text-white md:flex">
        <div className="border-b border-slate-800 px-4 py-4">
          <p className="text-xs font-bold uppercase tracking-widest text-blue-400">
            R.E.A.C.H
          </p>
          <p className="mt-0.5 text-xs font-medium leading-snug text-slate-200">
            Rapid Emergency Assessment &amp; Coordination Hub
          </p>
        </div>
        <div className="flex-1 overflow-y-auto">{renderLinks()}</div>
        <div className="border-t border-slate-800 p-4 text-xs text-slate-400">
          Prototype Decision-Support Only
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen ? (
        <div className="fixed inset-0 z-40 flex md:hidden">
          <div
            className="fixed inset-0 bg-slate-900/60"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative z-50 flex w-64 flex-col bg-slate-900 text-white">
            <div className="flex items-center justify-between border-b border-slate-800 px-4 py-4">
              <span className="text-sm font-bold text-white">R.E.A.C.H</span>
              <button
                type="button"
                aria-label="Close navigation menu"
                onClick={() => setMobileOpen(false)}
                className="rounded p-1 text-slate-300 hover:bg-slate-800"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto">
              {renderLinks(() => setMobileOpen(false))}
            </div>
          </aside>
        </div>
      ) : null}

      {/* Main Content Shell */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center justify-between border-b border-slate-200 bg-white px-4 shadow-xs">
          <div className="flex items-center gap-3">
            <button
              type="button"
              aria-label="Open navigation menu"
              onClick={() => setMobileOpen(true)}
              className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 md:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="text-sm font-semibold text-slate-800">
              R.E.A.C.H — Mumbai Operations
            </span>
            <StatusBadge label="PROTOTYPE / SIMULATED DATA" tone="amber" />
          </div>

          <div className="flex items-center gap-3">
            {user ? (
              <>
                <div className="hidden text-right sm:block">
                  <p className="text-xs font-semibold text-slate-800">{user.subject}</p>
                  <p className="text-[11px] text-slate-500">{user.role}</p>
                </div>
                <StatusBadge label={user.role} tone="blue" />
              </>
            ) : null}
            <button
              type="button"
              onClick={logout}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 px-2.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span>Logout</span>
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
