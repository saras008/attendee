export type Period = "day" | "week" | "month";

export function addDays(isoDate: string, days: number): string {
  const date = new Date(`${isoDate}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

export function weekday(date: string) {
  return (new Date(date).getUTCDay() + 6) % 7;
}

export function monday(date: string) {
  return addDays(date, -weekday(date));
}

export function shiftPeriod(anchor: string, period: Period, direction: number) {
  if (period !== "month") return addDays(anchor, direction * (period === "week" ? 7 : 1));
  const date = new Date(anchor);
  date.setUTCMonth(date.getUTCMonth() + direction, 1);
  return date.toISOString().slice(0, 10);
}

export function calendarDates(anchor: string, period: Period) {
  if (period === "day") return [anchor];
  if (period === "week") return Array.from({ length: 7 }, (_, i) => addDays(monday(anchor), i));
  const first = anchor.slice(0, 8) + "01";
  const days = new Date(addDays(shiftPeriod(first, "month", 1), -1)).getUTCDate();
  return Array.from({ length: days }, (_, i) => addDays(first, i));
}

export function minutesLabel(minutes: number) {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return rest ? `${hours}j ${rest}m` : `${hours}j`;
}
