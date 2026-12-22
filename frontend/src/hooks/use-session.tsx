"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { usePathname, useRouter } from "next/navigation";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  type ReactNode,
} from "react";

import { ApiError, sessionRequest } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { PermissionKey, SessionPayload } from "@/lib/api/types";
import { hasPermission } from "@/lib/auth/permissions";

interface SessionContextValue {
  session: SessionPayload | null;
  isLoading: boolean;
  isError: boolean;
  isSuperAdmin: boolean;
  logout: () => void;
  isLoggingOut: boolean;
  can: (permission: PermissionKey) => boolean;
  refresh: () => Promise<unknown>;
}

const SessionContext = createContext<SessionContextValue | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const router = useRouter();
  const pathname = usePathname();

  const query = useQuery({
    queryKey: ["session"],
    queryFn: () => sessionRequest<SessionPayload>(endpoints.auth.session),
    retry: false,
    staleTime: 60_000,
    refetchInterval: 60_000,
    refetchOnWindowFocus: true,
  });

  useEffect(() => {
    function onUnauthorized() {
      void queryClient.invalidateQueries({ queryKey: ["session"] });
    }
    window.addEventListener("sa:unauthorized", onUnauthorized);
    return () => window.removeEventListener("sa:unauthorized", onUnauthorized);
  }, [queryClient]);

  useEffect(() => {
    if (pathname === "/login" || !query.isError) return;
    const error = query.error;
    if (error instanceof ApiError && error.status !== 401) return;
    const next = encodeURIComponent(pathname + (typeof window !== "undefined" ? window.location.search : ""));
    router.replace(`/login?next=${next}`);
  }, [pathname, query.error, query.isError, router]);

  const logoutMutation = useMutation({
    mutationFn: () => sessionRequest<void>(endpoints.auth.logout, { method: "POST" }),
    onSettled: async () => {
      await queryClient.clear();
      router.replace("/login");
    },
  });

  const { data, isPending, isError, refetch } = query;
  const { mutate: logoutMutate, isPending: isLoggingOut } = logoutMutation;
  const value = useMemo<SessionContextValue>(
    () => ({
      session: data ?? null,
      isLoading: isPending,
      isError,
      isSuperAdmin: Boolean(data?.permissions?.roles?.includes("super_admin")),
      logout: () => logoutMutate(),
      isLoggingOut,
      can: (permission) => hasPermission(data?.permissions, permission),
      refresh: () => refetch(),
    }),
    [data, isPending, isError, isLoggingOut, logoutMutate, refetch],
  );

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionContextValue {
  const context = useContext(SessionContext);
  if (!context) throw new Error("useSession must be used inside SessionProvider");
  return context;
}

export function usePermissions() {
  const { session } = useSession();
  return useCallback(() => session?.permissions ?? null, [session]);
}
