// Current-user context and role helpers. The session itself is the HttpOnly cookie (D18).
import { createContext, useContext, type ReactNode } from "react";
import { Navigate, useLocation } from "react-router";
import { ApiError } from "@/api/client";
import { useMe } from "@/api/hooks";
import type { Role, User } from "@/api/types";
import { Alert, PageLoading } from "@/components/ui";
import { errorMessage } from "@/api/client";

const AuthContext = createContext<User | null>(null);

const RANK: Record<Role, number> = { viewer: 0, engineer: 1, approver: 2, admin: 3 };

/** True when `role` is at least `min` in the viewer < engineer < approver < admin ladder. */
export function hasRole(role: Role | undefined, min: Role): boolean {
  return role !== undefined && RANK[role] >= RANK[min];
}

export function useCurrentUser(): User {
  const user = useContext(AuthContext);
  if (!user) throw new Error("useCurrentUser must be used inside <RequireAuth>");
  return user;
}

/** Role capabilities from api.md "Roles". */
export function usePermissions() {
  const user = useCurrentUser();
  return {
    canEdit: hasRole(user.role, "engineer"),
    canApprove: hasRole(user.role, "approver"),
    isAdmin: user.role === "admin",
  };
}

export function RequireAuth({ children }: { children: ReactNode }) {
  const me = useMe();
  const location = useLocation();
  if (me.isPending) return <PageLoading label="Checking session…" />;
  if (me.error) {
    if (me.error instanceof ApiError && me.error.status === 401) {
      const next = encodeURIComponent(location.pathname + location.search);
      return <Navigate to={`/login?next=${next}`} replace />;
    }
    return (
      <div className="mx-auto max-w-xl p-8">
        <Alert tone="bad" title="Cannot reach the DataSheet Pilot API">
          {errorMessage(me.error)}. Start the backend on port 8000 (see AGENTS.md §6).
        </Alert>
      </div>
    );
  }
  return <AuthContext.Provider value={me.data}>{children}</AuthContext.Provider>;
}
