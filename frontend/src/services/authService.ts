import type { AuthUser, UserRole } from "../types/api";

const VALID_ROLES = new Set<UserRole>([
  "DISPATCHER",
  "HOSPITAL_STAFF",
  "AMBULANCE_CREW",
  "ADMIN",
]);

export function decodeJwtPayload(token: string): AuthUser {
  const parts = token.trim().split(".");
  if (parts.length !== 3) {
    throw new Error("Invalid JWT format. Expected 3 dot-separated segments.");
  }
  const base64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
  const padded = base64 + "=".repeat((4 - (base64.length % 4)) % 4);
  const decoded = JSON.parse(atob(padded)) as Record<string, unknown>;

  const role = decoded.role as UserRole;
  const sub = typeof decoded.sub === "string" ? decoded.sub : "";
  const exp = typeof decoded.exp === "number" ? decoded.exp : 0;

  if (!sub || !VALID_ROLES.has(role)) {
    throw new Error("JWT payload missing valid 'sub' or 'role' claim.");
  }
  if (exp * 1000 <= Date.now()) {
    throw new Error("JWT token has expired.");
  }

  return {
    subject: sub,
    role,
    hospitalId: typeof decoded.hospital_id === "string" ? decoded.hospital_id : null,
    caseId: typeof decoded.case_id === "string" ? decoded.case_id : null,
    exp,
  };
}
