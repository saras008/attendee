"use client";

import type { ReactNode } from "react";

import { useSession } from "@/hooks/use-session";
import type { PermissionKey } from "@/lib/api/types";

interface PermissionGateProps {
  permission: PermissionKey | PermissionKey[];
  children: ReactNode;
  fallback?: ReactNode;
}

export function PermissionGate({
  permission,
  children,
  fallback = null,
}: PermissionGateProps) {
  const { can } = useSession();
  const keys = Array.isArray(permission) ? permission : [permission];
  const allowed = keys.some((key) => can(key));
  return allowed ? <>{children}</> : <>{fallback}</>;
}
