import type { BadgeProps } from "@/components/ui/badge";

export type SiteStatus = "terpenuhi" | "perlu_perhatian" | "kekurangan" | "tanpa_shift_aktif";

export const siteStatusStyle: Record<SiteStatus, {
  label: string;
  color: string;
  badge: BadgeProps["variant"];
  marker: string;
}> = {
  terpenuhi: { label: "Terpenuhi", color: "#187345", badge: "success", marker: "✓" },
  perlu_perhatian: { label: "Perlu perhatian", color: "#c98600", badge: "warning", marker: "!" },
  kekurangan: { label: "Kekurangan personel", color: "#b42339", badge: "danger", marker: "!" },
  tanpa_shift_aktif: { label: "Tanpa shift aktif", color: "#657b94", badge: "secondary", marker: "–" },
};

export function siteStatusFor(value: string) {
  return siteStatusStyle[value as SiteStatus] ?? siteStatusStyle.tanpa_shift_aktif;
}
