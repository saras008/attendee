export const DEFAULT_TIMEZONE = "Asia/Jakarta";

export const SITE_TIMES: Record<string, { offset: string; label: string }> = {
  "Asia/Jakarta": { offset: "+07:00", label: "WIB" },
  "Asia/Makassar": { offset: "+08:00", label: "WITA" },
  "Asia/Jayapura": { offset: "+09:00", label: "WIT" },
};

export function resolveTimeZone(name?: string | null): string {
  if (!name) return DEFAULT_TIMEZONE;
  if (Object.hasOwn(SITE_TIMES, name)) return name;
  try {
    new Intl.DateTimeFormat("en-US", { timeZone: name }).format(0);
    return name;
  } catch {
    return DEFAULT_TIMEZONE;
  }
}

export function zoneLabel(name?: string | null): string {
  const zone = resolveTimeZone(name);
  return SITE_TIMES[zone]?.label ?? zone;
}

export function timestampIn(
  zone?: string | null,
  options: Intl.DateTimeFormatOptions = {},
) {
  const granular = [
    "weekday", "era", "year", "month", "day", "hour", "minute", "second",
    "fractionalSecondDigits", "dayPeriod", "hour12", "hourCycle", "timeZoneName",
  ].some((key) => key in options);
  const defaults = granular ? {} : { dateStyle: "medium" as const, timeStyle: "short" as const };
  return new Intl.DateTimeFormat("id-ID", {
    ...defaults,
    ...options,
    timeZone: resolveTimeZone(zone),
  });
}

export function clockIn(zone?: string | null) {
  return new Intl.DateTimeFormat("id-ID", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: resolveTimeZone(zone),
  });
}

export function formatClock(value: string | number | Date, zone?: string | null) {
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: resolveTimeZone(zone),
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(new Date(value));
}

export function formatTime(
  value: string | number | Date | null | undefined,
  zone?: string | null,
) {
  if (value == null) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return formatClock(date, zone);
}

export function formatTimeWithZone(
  value: string | number | Date,
  zone?: string | null,
) {
  const safeZone = resolveTimeZone(zone);
  return `${formatClock(value, safeZone)} ${zoneLabel(safeZone)}`;
}

export function localDateIn(zone?: string | null, at: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: resolveTimeZone(zone),
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(at);
}

export function localInput(value: string, timezone?: string | null) {
  const format = new Intl.DateTimeFormat("sv-SE", {
    timeZone: resolveTimeZone(timezone),
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });
  return format.format(new Date(value)).replace(" ", "T");
}

export function formatWindow(start: string, end: string, timezone?: string | null) {
  const dateFormat = new Intl.DateTimeFormat("id-ID", {
    timeZone: resolveTimeZone(timezone),
    dateStyle: "medium",
    timeStyle: "short",
  });
  return dateFormat.formatRange(new Date(start), new Date(end));
}

export function dateLabel(
  day: string,
  options: Intl.DateTimeFormatOptions = { day: "numeric", month: "short" },
) {
  const date = day.includes("T") ? new Date(day) : new Date(`${day}T12:00:00Z`);
  return new Intl.DateTimeFormat("id-ID", { ...options, timeZone: "UTC" }).format(date);
}

// Resolve both offsets around a local clock change. A gap or repeated time has no unique instant.
export function siteInstant(value: string, zone: string) {
  const wallTime = Date.parse(value + ":00Z");
  if (!Number.isFinite(wallTime)) return null;
  const matches = new Set<number>();
  for (const days of [-1, 0, 1]) {
    const sample = wallTime + days * 86_400_000;
    const local = localInput(new Date(sample).toISOString(), zone);
    const offset = Date.parse(local + ":00Z") - sample;
    const instant = wallTime - offset;
    if (localInput(new Date(instant).toISOString(), zone) === value) matches.add(instant);
  }
  return matches.size === 1 ? [...matches][0] : null;
}
