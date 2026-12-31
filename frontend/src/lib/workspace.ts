import {
  flattenNavItems,
  visibleNavigation,
  type NavItem,
} from "./auth/permissions";
import type { PermissionsPayload } from "./api/types";

export type Options = {
  version: number;
  home: string;
  favorites: string[];
  compact: boolean;
  hide_region: boolean;
  office_id: string | null;
  contract: "" | "aktif" | "perpanjangan" | "tanpa_kontrak";
  summary_first: boolean;
  tips: boolean;
  language: "id";
};
export type Workspace = {
  options: Options;
  sites: { id: string; name: string }[];
  can_send: boolean;
};
export function menuFor(permissions: PermissionsPayload) {
  return flattenNavItems(
    visibleNavigation(permissions).flatMap((section) => section.items),
  );
}
export function landing(items: NavItem[], home?: string) {
  return (
    items.find((item) => item.href === home)?.href ??
    items[0]?.href ??
    "/dashboard"
  );
}
export function sidebar(
  sections: ReturnType<typeof visibleNavigation>,
  favorites: string[],
) {
  const names = [
    "Favorit",
    "Ringkasan",
    "Operasional",
    "Layanan",
    "Sumber Daya Manusia",
    "Organisasi",
    "Klien & Kontrak",
    "Keuangan",
    "Laporan",
    "Administrasi",
    "Sistem",
  ];
  const groups = names.map((title) => ({ title, items: [] as NavItem[] }));
  const bySection: Record<string, number> = {
    "Kehadiran & Shift": 2,
    Driver: 3,
    Patroli: 3,
    Kebersihan: 3,
    Organisasi: 5,
    "Klien & layanan": 6,
  };
  const byPath: Record<string, number> = {
    "/dashboard": 1,
    "/employees": 4,
    "/billing": 7,
    "/reports": 8,
    "/audit": 9,
    "/settings": 9,
  };
  for (const section of sections)
    for (const item of section.items) {
      const path = item.href;
      const index = byPath[path] ?? bySection[section.title] ?? 10;
      const entry =
        index === 3
          ? { ...item, label: section.title + " · " + item.label }
          : item;
      groups[index].items.push(entry);
      for (const link of flattenNavItems([entry]))
        if (favorites.includes(link.href)) groups[0].items.push(link);
    }
  return groups.filter((group) => group.items.length);
}
export function legacyUrl(
  path: string,
  params: Record<string, string | string[] | undefined>,
) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (typeof value !== "string") continue;
    if (
      (key === "page" && /^[1-9]\d{0,4}$/.test(value)) ||
      (key === "page_size" && ["10", "25", "50", "100"].includes(value)) ||
      (["date", "date_from", "date_to"].includes(key) &&
        /^\d{4}-\d\d-\d\d$/.test(value))
    )
      query.set(key, value);
  }
  return path + (query.size ? "?" + query.toString() : "");
}
