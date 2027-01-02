import type { PermissionKey, PermissionsPayload } from "@/lib/api/types";

export const ALL_PERMISSIONS: PermissionKey[] = [
  "driver.portal_only",
  "driver.reports",
  "driver.monitor",
  "dashboard.read",
  "client_portal.read",
  "organizations.read",
  "organizations.write",
  "offices.read",
  "offices.write",
  "departments.read",
  "departments.write",
  "positions.read",
  "positions.write",
  "positions.metrics.read",
  "employees.read",
  "employees.metrics.read",
  "employees.write",
  "employees.import",
  "accounts.manage",
  "reports.read",
  "reports.photo_backup",
  "reports.export",
  "reports.personal_detail",
  "reports.payroll",
  "reports.approve",
  "reports.lock",
  "reports.reopen",
  "reports.governance",
  "audit.read",
  "users.read",
  "roles.read",
  "system_health.read",
  "storage_settings.manage",
];

const ANNOUNCEMENT_ROLES = ["super_admin", "hr_admin", "office_admin"];
const SITE_CLIENT_ROLES = ["super_admin", "hr_admin", "office_admin", "auditor"];
const OPERATIONS_MANAGE_ROLES = [
  "super_admin",
  "hr_admin",
  "office_admin",
  "bujp_admin",
  "squad_leader",
  "korlap",
];
const CLEANING_MANAGE_ROLES = [...OPERATIONS_MANAGE_ROLES, "supervisor"];
const LEAVE_REVIEW_ROLES = ["super_admin", "hr_admin", "office_admin", "supervisor", "squad_leader", "korlap"];
const SHIFT_TEMPLATE_READ_ROLES = [
  "super_admin",
  "hr_admin",
  "office_admin",
  "supervisor",
  "auditor",
  "squad_leader",
  "bujp_admin",
  "korlap",
];

export interface NavItem {
  label: string;
  href: string;
  permission: PermissionKey;
  // Jika diisi, salah satu izin ini juga membuka item (OR dengan `permission`).
  anyPermissions?: PermissionKey[];
  // Jika diisi, pengguna wajib memiliki salah satu peran ini selain izin di atas.
  roles?: string[];
  keywords?: string;
  preview?: boolean;
  // Halaman di dalam modul tetap memiliki aturan akses dan URL sendiri.
  moduleHref?: string;
  moduleTab?: boolean;
  activeTab?: string;
  // Grup submenu: href berisi tujuan default (anak pertama), item induk tidak punya halaman sendiri.
  children?: NavItem[];
}

export const NAV_SECTIONS: Array<{ title: string; items: NavItem[] }> = [
  {
    title: "Ringkasan",
    items: [{ label: "Ringkasan", href: "/dashboard", permission: "dashboard.read" }],
  },
  {
    title: "Organisasi",
    items: [
      { label: "Lokasi operasional", href: "/offices", permission: "offices.read", roles: SITE_CLIENT_ROLES, keywords: "site client lokasi kontrak personel geofence" },
      { label: "Penempatan tim", moduleHref: "/offices", moduleTab: true, href: "/offices/placements", permission: "employees.write", roles: ["hr_admin", "office_admin", "super_admin"] },
      { label: "Penempatan Driver", moduleHref: "/offices", activeTab: "/offices/placements", href: "/driver/placements", permission: "employees.write", roles: ["super_admin", "hr_admin"] },
      { label: "Karyawan", href: "/employees", permission: "employees.read" },
      { label: "Administrasi Driver", moduleHref: "/employees", moduleTab: true, href: "/driver", permission: "employees.write", roles: ["super_admin", "hr_admin"], keywords: "kendaraan SIM pengemudi" },
      { label: "Kendaraan", activeTab: "/driver", moduleHref: "/employees", href: "/driver/vehicles", permission: "employees.write", roles: ["super_admin", "hr_admin"] },
      { label: "Divisi & Jabatan", href: "/structure", permission: "departments.read", anyPermissions: ["positions.read"], keywords: "department position divisi jabatan struktur organisasi" },
      { label: "Pengumuman", href: "/announcements", permission: "employees.read", roles: ANNOUNCEMENT_ROLES, keywords: "pengumuman broadcast info karyawan" },
    ],
  },
  {
    title: "Kehadiran & Shift",
    items: [
      {
        label: "Kehadiran & Shift",
        href: "/attendance/live",
        permission: "employees.read",
        children: [
          { label: "Shift berjalan & Catatan absensi", href: "/attendance/live", permission: "employees.read" },
          { label: "Penjadwalan Shift", href: "/schedules", permission: "employees.read" },
          { label: "Template shift", href: "/shift-templates", permission: "employees.read", roles: SHIFT_TEMPLATE_READ_ROLES },
          { label: "Kebijakan Absensi", href: "/attendance-policies", permission: "employees.write", roles: ["hr_admin", "super_admin", "supervisor"], keywords: "policy absensi geofence biometrik" },
          { label: "Cuti & Izin", href: "/leave", permission: "employees.read", roles: LEAVE_REVIEW_ROLES, keywords: "cuti izin approval setujui tolak" },
        ],
      },
    ],
  },
  {
    title: "Kebersihan",
    items: [
      {
        label: "Area",
        href: "/cleaning/areas",
        permission: "employees.read",
        roles: CLEANING_MANAGE_ROLES,
        keywords: "cleaning area checklist penugasan site",
      },
    ],
  },
  {
    title: "Patroli",
    items: [
      {
        label: "Pos dan insiden",
        href: "/patrol/security",
        permission: "employees.read",
        roles: OPERATIONS_MANAGE_ROLES,
        keywords: "keamanan pos tamu buku mutasi insiden SOS",
      },
      {
        label: "Rute",
        href: "/patrol/routes",
        permission: "employees.read",
        roles: OPERATIONS_MANAGE_ROLES,
        keywords: "patroli rute checkpoint urutan jadwal security",
      },
      {
        label: "Monitoring",
        href: "/patrol/monitoring",
        permission: "employees.read",
        roles: OPERATIONS_MANAGE_ROLES,
        keywords: "patroli monitoring status tim scan checkpoint insiden",
      },
    ],
  },
  {
    title: "Driver",
    items: [
      { label: "Dashboard Driver", moduleHref: "/driver/monitor", href: "/driver/dashboard", permission: "driver.monitor", roles: ["supervisor", "hr_admin"] },
      { label: "Penjadwalan Driver", moduleHref: "/schedules", href: "/driver/scheduling", permission: "employees.write", roles: ["super_admin", "hr_admin"] },
      { label: "Perjalanan", moduleHref: "/driver/monitor", href: "/driver/journeys", permission: "driver.monitor", roles: ["supervisor", "hr_admin"] },
      { label: "Monitoring", href: "/driver/monitor", permission: "driver.monitor", roles: ["supervisor", "hr_admin"] },
    ],
  },
  {
    title: "Klien & layanan",
    items: [
      { label: "Portal Driver", href: "/driver/portal", permission: "driver.reports", roles: ["client_viewer"] },
      {
        label: "Portal operasional klien",
        href: "/client-portal",
        permission: "client_portal.read",
        keywords: "pelanggan pemantauan patroli mutasi",
      },
    ],
  },
  {
    title: "Laporan & tata kelola",
    items: [
      {
        label: "Laporan",
        href: "/reports",
        permission: "reports.read",
        anyPermissions: ["client_portal.read"],
      },
      { label: "Laporan Driver", moduleHref: "/reports", moduleTab: true, href: "/driver/reports", permission: "driver.reports" },
      { label: "Log audit", href: "/audit", permission: "audit.read" },
      { label: "Pusat Bantuan", href: "/support", permission: "dashboard.read" },
      { label: "Aplikasi Mobile", href: "/mobile-config", roles: ["super_admin", "hr_admin"], permission: "users.read" },
      { label: "Akun & Hak Akses", href: "/settings", permission: "users.read", keywords: "pengaturan pengguna user account role hak akses" },
      { label: "Kesehatan sistem", href: "/system-health", permission: "system_health.read" },
      { label: "Penyimpanan bukti", href: "/storage-settings", permission: "storage_settings.manage" },
      { label: "Backup Foto", href: "/photo-backups", permission: "reports.photo_backup" },
    ],
  },
  {
    title: "Pengaturan Sistem",
    items: [
      { label: "Backup & Restore", href: "/database-backups", permission: "system_health.read", roles: ["super_admin"], keywords: "pengaturan sistem cadangan database pemulihan" },
    ],
  },
];

export function hasPermission(
  permissions: PermissionsPayload | null | undefined,
  permission: PermissionKey,
): boolean {
  if (!permissions) return false;
  if (permission === "client_portal.read" && permissions.release_features?.client_portal !== true) return false;
  return permissions.permissions?.[permission] === true;
}

export function hasAnyPermission(
  permissions: PermissionsPayload | null | undefined,
  keys: PermissionKey[],
): boolean {
  return keys.some((key) => hasPermission(permissions, key));
}

export function isPreviewFeatureEnabled(): boolean {
  return process.env.NODE_ENV !== "production" || process.env.NEXT_PUBLIC_PREVIEW_PAGES_ENABLED === "true";
}

export function hasAnyRole(permissions: PermissionsPayload | null | undefined, roles: string[]): boolean {
  if (!permissions) return false;
  return roles.some((role) => permissions.roles?.includes(role));
}

function isNavItemVisible(item: NavItem, permissions: PermissionsPayload | null | undefined, previewEnabled: boolean): boolean {
  if (item.href.startsWith("/patrol/") && !permissions?.permissions["dashboard.security"]) return false;
  if (item.href.startsWith("/cleaning/") && !permissions?.permissions["dashboard.cleaning"]) return false;
  if (item.href === "/offices/placements" && !hasPermission(permissions, "offices.read")) return false;
  if (permissions?.driver_outsourcing && ["/driver/vehicles", "/driver/journeys"].includes(item.href)) return false;
  if (["/driver", "/driver/placements", "/driver/scheduling", "/driver/vehicles"].includes(item.href) && !permissions?.driver_admin) return false;
  if (item.preview && !previewEnabled) return false;
  if (item.children) {
    return item.children.some((child) => isNavItemVisible(child, permissions, previewEnabled));
  }
  if (item.roles && !hasAnyRole(permissions, item.roles)) return false;
  if (item.href === "/attendance-policies" && hasAnyRole(permissions, ["supervisor"])) {
    return hasPermission(permissions, "employees.read");
  }
  if (item.anyPermissions && hasAnyPermission(permissions, item.anyPermissions)) return true;
  return hasPermission(permissions, item.permission);
}

// Memeriksa izin dan peran untuk href halaman; halaman tanpa entri navigasi dianggap bebas.
export function canAccessNavHref(href: string, permissions: PermissionsPayload | null | undefined): boolean {
  if (/^\/client-portal(?:\/|$)/.test(href)) return hasPermission(permissions, "client_portal.read");
  if (/^\/(billing|roster)(?:\/|$)/.test(href)) return false; // No standalone preview pages.
  for (const section of NAV_SECTIONS) {
    const item = flattenNavItems(section.items).find((entry) => entry.href === href);
    if (item) return isNavItemVisible(item, permissions, true);
  }
  return true;
}

export function visibleNavigation(permissions: PermissionsPayload | null | undefined) {
  const previewEnabled = isPreviewFeatureEnabled();
  return NAV_SECTIONS.map((section) => ({
    ...section,
    items: section.items
      .filter((item) => !item.moduleHref && isNavItemVisible(item, permissions, previewEnabled))
      .map((item) => item.children
        ? { ...item, children: item.children.filter((child) => isNavItemVisible(child, permissions, previewEnabled)) }
        : item),
  })).filter((section) => section.items.length > 0);
}

// Mengembalikan item yang bisa menjadi halaman (grup submenu diganti anak-anaknya).
export function flattenNavItems(items: NavItem[]): NavItem[] {
  return items.flatMap((item) => (item.children ? flattenNavItems(item.children) : [item]));
}

const pages = flattenNavItems(NAV_SECTIONS.flatMap((section) => section.items));

export function moduleHref(pathname: string) {
  return pages.find((page) => page.href === pathname)?.moduleHref ?? pathname;
}

export function moduleTabs(pathname: string, permissions: PermissionsPayload) {
  const parent = moduleHref(pathname);
  const tabs = pages.filter((page) =>
    (page.href === parent || (page.moduleTab && page.moduleHref === parent)) &&
    isNavItemVisible(page, permissions, isPreviewFeatureEnabled()),
  );
  return tabs.length > 1 ? tabs : [];
}

// Memilih href paling spesifik agar path anak tidak ikut menyalakan item induknya.
export function findActiveNavHref(pathname: string, items: NavItem[]): string | null {
  let best: string | null = null;
  for (const item of flattenNavItems(items)) {
    const matches = pathname === item.href || pathname.startsWith(`${item.href}/`);
    if (matches && (best === null || item.href.length > best.length)) best = item.href;
  }
  return best;
}

export function findRequiredPermission(href: string): PermissionKey | null {
  for (const section of NAV_SECTIONS) {
    const item = flattenNavItems(section.items).find((entry) => entry.href === href);
    if (item) return item.permission;
  }
  return null;
}

export const ROLE_LABELS: Record<string, string> = {
  super_admin: "Super Admin",
  hr_admin: "Admin SDM",
  office_admin: "Admin lokasi",
  supervisor: "Supervisor",
  auditor: "Auditor",
  client_viewer: "Pemantau klien",
  squad_leader: "Komandan regu",
  bujp_admin: "Admin BUJP",
  korlap: "Korlap",
  employee: "Personel",
};
