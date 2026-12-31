"use client";

import { useSyncExternalStore } from "react";

import { daysAgoISO, todayISO } from "@/lib/utils";

export interface DashboardFilters {
  organizationId: string;
  officeId: string;
  dateFrom: string;
  dateTo: string;
  trendRange: "7" | "30" | "custom";
}

const STORAGE_KEY = "smart-attendance:dashboard-filters:v1";
const CHANGE_EVENT = "smart-attendance:dashboard-filters";

function defaultFilters(): DashboardFilters {
  return {
    organizationId: "",
    officeId: "",
    dateFrom: daysAgoISO(6),
    dateTo: todayISO(),
    trendRange: "7",
  };
}

function safeParse(raw: string | null): Partial<DashboardFilters> {
  if (!raw) return {};
  try {
    const value = JSON.parse(raw) as Partial<DashboardFilters>;
    return value && typeof value === "object" ? value : {};
  } catch {
    return {};
  }
}

function filterSnapshot(): string {
  if (typeof window === "undefined") return JSON.stringify(defaultFilters());
  const stored = safeParse(window.localStorage.getItem(STORAGE_KEY));
  const params = new URLSearchParams(window.location.search);
  const trendRange = params.get("trend_range");
  return JSON.stringify({
    ...defaultFilters(),
    ...stored,
    ...(params.has("organization_id")
      ? { organizationId: params.get("organization_id") ?? "" }
      : {}),
    ...(params.has("office_id") ? { officeId: params.get("office_id") ?? "" } : {}),
    ...(params.has("date_from") ? { dateFrom: params.get("date_from") ?? "" } : {}),
    ...(params.has("date_to") ? { dateTo: params.get("date_to") ?? "" } : {}),
    ...(trendRange === "7" || trendRange === "30" || trendRange === "custom"
      ? { trendRange }
      : {}),
  });
}

function subscribe(listener: () => void) {
  window.addEventListener(CHANGE_EVENT, listener);
  window.addEventListener("popstate", listener);
  return () => {
    window.removeEventListener(CHANGE_EVENT, listener);
    window.removeEventListener("popstate", listener);
  };
}

export function useGlobalDashboardFilters() {
  const snapshot = useSyncExternalStore(
    subscribe,
    filterSnapshot,
    () => JSON.stringify(defaultFilters()),
  );
  const filters = JSON.parse(snapshot) as DashboardFilters;

  function update(next: Partial<DashboardFilters>) {
    const merged = { ...filters, ...next };
    window.localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({
        organizationId: merged.organizationId,
        officeId: merged.officeId,
        dateFrom: merged.dateFrom,
        dateTo: merged.dateTo,
        trendRange: merged.trendRange,
      }),
    );
    const url = new URL(window.location.href);
    const query = dashboardQuery(merged);
    for (const [key, value] of Object.entries(query)) {
      if (value) url.searchParams.set(key, value);
      else url.searchParams.delete(key);
    }
    window.history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`);
    window.dispatchEvent(new Event(CHANGE_EVENT));
  }

  return {
    ...filters,
    update,
    reset() {
      window.localStorage.removeItem(STORAGE_KEY);
      const url = new URL(window.location.href);
      for (const key of Object.keys(dashboardQuery(defaultFilters()))) {
        url.searchParams.delete(key);
      }
      window.history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`);
      window.dispatchEvent(new Event(CHANGE_EVENT));
    },
  };
}

export function dashboardQuery(
  filters: Pick<DashboardFilters, "organizationId" | "officeId" | "dateFrom" | "dateTo" | "trendRange">,
): Record<string, string> {
  return {
    organization_id: filters.organizationId,
    office_id: filters.officeId,
    date_from: filters.dateFrom,
    date_to: filters.dateTo,
    trend_range: filters.trendRange,
  };
}

export function dashboardHref(
  filters: Pick<DashboardFilters, "organizationId" | "officeId" | "dateFrom" | "dateTo" | "trendRange">,
): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(dashboardQuery(filters))) {
    if (value) params.set(key, value);
  }
  return `/dashboard?${params.toString()}`;
}

export function withDashboardContext(href: string, filters: DashboardFilters): string {
  if (href.startsWith("#")) return href;
  const [path, hash = ""] = href.split("#", 2);
  const separator = path.includes("?") ? "&" : "?";
  const context = new URLSearchParams(dashboardQuery(filters));
  context.set("from", "dashboard");
  return `${path}${separator}${context.toString()}${hash ? `#${hash}` : ""}`;
}

export interface SummaryFilters {
  organization: string;
  service: string;
  office: string;
  date: string;
  days: "7" | "30";
}

const SUMMARY_STORAGE_KEY = "smart-attendance:summary-filters:v1";
const SUMMARY_CHANGE_EVENT = "smart-attendance:summary-filters";

function defaultSummaryFilters(): SummaryFilters {
  return { organization: "", service: "", office: "", date: "", days: "7" };
}

function summarySnapshot(storageKey: string, initialOffice: string): string {
  if (typeof window === "undefined") return JSON.stringify(defaultSummaryFilters());
  const stored = safeParse(window.localStorage.getItem(storageKey));
  const params = new URLSearchParams(window.location.search);
  const days = params.get("days");
  return JSON.stringify({
    ...defaultSummaryFilters(),
    office: initialOffice,
    ...stored,
    ...(params.has("organization_id") ? { organization: params.get("organization_id") ?? "" } : {}),
    ...(params.has("service_line") ? { service: params.get("service_line") ?? "" } : {}),
    ...(params.has("office_id") ? { office: params.get("office_id") ?? "" } : {}),
    ...(params.has("target_date") ? { date: params.get("target_date") ?? "" } : {}),
    ...(days === "7" || days === "30" ? { days } : {}),
  });
}

function subscribeSummary(listener: () => void) {
  window.addEventListener(SUMMARY_CHANGE_EVENT, listener);
  window.addEventListener("popstate", listener);
  return () => {
    window.removeEventListener(SUMMARY_CHANGE_EVENT, listener);
    window.removeEventListener("popstate", listener);
  };
}

export function summaryQuery(filters: SummaryFilters): Record<string, string> {
  return {
    organization_id: filters.organization,
    service_line: filters.service,
    office_id: filters.office,
    target_date: filters.date,
    days: filters.days,
  };
}

export function useSummaryFilters(scope: string, initialOffice = "") {
  const storageKey = SUMMARY_STORAGE_KEY + ":" + scope;
  const snapshot = useSyncExternalStore(
    subscribeSummary,
    () => summarySnapshot(storageKey, initialOffice),
    () => JSON.stringify(defaultSummaryFilters()),
  );
  const filters = JSON.parse(snapshot) as SummaryFilters;

  function update(next: Partial<SummaryFilters>) {
    const merged = { ...filters, ...next };
    window.localStorage.setItem(storageKey, JSON.stringify(merged));
    const url = new URL(window.location.href);
    for (const [key, value] of Object.entries(summaryQuery(merged))) {
      if (value) url.searchParams.set(key, value);
      else url.searchParams.delete(key);
    }
    window.history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`);
    window.dispatchEvent(new Event(SUMMARY_CHANGE_EVENT));
  }

  return {
    ...filters,
    update,
    reset() {
      window.localStorage.removeItem(storageKey);
      const url = new URL(window.location.href);
      for (const key of Object.keys(summaryQuery(defaultSummaryFilters()))) url.searchParams.delete(key);
      window.history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`);
      window.dispatchEvent(new Event(SUMMARY_CHANGE_EVENT));
    },
  };
}
