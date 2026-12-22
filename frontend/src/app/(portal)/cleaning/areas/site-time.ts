export const SITE_TIMES: Record<string, { offset: string; label: string }> = {
  "Asia/Jakarta": { offset: "+07:00", label: "WIB" },
  "Asia/Makassar": { offset: "+08:00", label: "WITA" },
  "Asia/Jayapura": { offset: "+09:00", label: "WIT" },
};

export function localInput(value: string, timezone: string) {
  const format = new Intl.DateTimeFormat("sv-SE", {
    timeZone: timezone, year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  });
  return format.format(new Date(value)).replace(" ", "T");
}

export function formatWindow(start: string, end: string, timezone: string) {
  const dateFormat = new Intl.DateTimeFormat("id-ID", {
    timeZone: timezone, dateStyle: "medium", timeStyle: "short",
  });
  return dateFormat.formatRange(new Date(start), new Date(end));
}

