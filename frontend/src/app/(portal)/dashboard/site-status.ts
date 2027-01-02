import type { BadgeProps } from "@/components/ui/badge";

type Style = { label: string; color: string; badge: BadgeProps["variant"]; marker: string };

export const siteStatusStyle = {
  insiden_kritis: { label: "Insiden kritis", color: "#b42339", badge: "danger", marker: "!!" },
  kekurangan: { label: "Kekurangan personel", color: "#b42339", badge: "danger", marker: "−" },
  data_tidak_tersedia: { label: "Data tidak tersedia", color: "#111111", badge: "secondary", marker: "?" },
  perlu_perhatian: { label: "Perlu perhatian", color: "#ffca28", badge: "warning", marker: "!" },
  terpenuhi: { label: "Terpenuhi", color: "#187345", badge: "success", marker: "✓" },
  tanpa_shift_aktif: { label: "Tanpa shift aktif", color: "#ffffff", badge: "secondary", marker: "–" },
} as const satisfies Record<string, Style>;

export type SiteStatus = keyof typeof siteStatusStyle;
export const priority = Object.keys(siteStatusStyle) as SiteStatus[];

export function siteStatusFor(value: string) {
  return Object.hasOwn(siteStatusStyle, value)
    ? siteStatusStyle[value as SiteStatus] : siteStatusStyle.data_tidak_tersedia;
}

export function markerStyle(value: string) {
  const { color } = siteStatusFor(value);
  return { backgroundColor: color, color: color === "#ffffff" || color === "#ffca28" ? "#151515" : "#ffffff" };
}
