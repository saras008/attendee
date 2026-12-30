import type { BadgeProps } from "@/components/ui/badge";

export type SiteStatus = "terpenuhi" | "perlu_perhatian" | "kekurangan" | "tanpa_shift_aktif";

export const siteStatusStyle: Record<SiteStatus, {
  label: string;
  color: string;
  badge: BadgeProps["variant"];
  marker: string;
}> = {
  terpenuhi: { label: "Terpenuhi", color: "#059669", badge: "success", marker: "✓" },
  perlu_perhatian: { label: "Perlu perhatian", color: "#D97706", badge: "warning", marker: "!" },
  kekurangan: { label: "Kekurangan personel", color: "#DC2626", badge: "danger", marker: "!" },
  tanpa_shift_aktif: { label: "Tanpa shift aktif", color: "#64748B", badge: "secondary", marker: "–" },
};

export function siteStatusFor(value: string) {
  return siteStatusStyle[value as SiteStatus] ?? siteStatusStyle.tanpa_shift_aktif;
}
