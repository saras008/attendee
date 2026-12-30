"use client";

import { BrowserSessions } from "@/components/settings/browser-sessions";

import {
  Activity,
  BarChart3,
  Building2,
  ChevronDown,
  ChevronLeft,
  CalendarCheck,
  ChevronRight,
  ClipboardList,
  Fingerprint,
  HardDrive,
  HeartPulse,
  LayoutDashboard,
  LogOut,
  Megaphone,
  Menu,
  Route,
  ScrollText,
  Settings,
  ShieldCheck,
  Users,
  X,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useMemo, useState, type ReactNode } from "react";

import { GlobalSearch } from "@/components/shared/global-search";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Skeleton } from "@/components/ui/feedback";
import { useSession } from "@/hooks/use-session";
import {
  findActiveNavHref,
  canAccessNavHref,
  flattenNavItems,
  isPreviewFeatureEnabled,
  NAV_SECTIONS,
  ROLE_LABELS,
  visibleNavigation,
  type NavItem,
} from "@/lib/auth/permissions";
import { cn } from "@/lib/utils";

function titleizeScope(scope: string) {
  const labels: Record<string, string> = {
    all_organizations: "Semua organisasi",
    organization: "Cakupan organisasi",
    office: "Cakupan lokasi",
    team: "Cakupan tim",
    audit_scope: "Cakupan audit",
    self: "Akun sendiri",
  };
  return labels[scope] ?? scope.replace(/_/g, " ");
}

const ICONS: Record<string, LucideIcon> = {
  "/dashboard": LayoutDashboard,
  "/offices": Building2,
  "/employees": Users,
  "/announcements": Megaphone,
  "/attendance/live": CalendarCheck,
  "/cleaning/areas": ClipboardList,
  "/patrol/routes": Route,
  "/client-portal": ShieldCheck,
  "/reports": BarChart3,
  "/audit": ScrollText,
  "/settings": Settings,
  "/system-health": HeartPulse,
  "/storage-settings": HardDrive,
};

function NavLinks({ onNavigate, collapsed = false }: { onNavigate?: () => void; collapsed?: boolean }) {
  const { session } = useSession();
  const pathname = usePathname();
  const sections = useMemo(() => visibleNavigation(session?.permissions), [session]);
  const activeHref = useMemo(
    () => findActiveNavHref(pathname, sections.flatMap((section) => section.items)),
    [pathname, sections],
  );
  const [openGroups, setOpenGroups] = useState<Record<string, boolean>>({});

  function renderLink(item: NavItem, isChild = false) {
    const Icon = ICONS[item.href] ?? Activity;
    const active = item.href === activeHref;
    return (
      <Link
        key={item.label}
        href={item.href}
        onClick={onNavigate}
        title={collapsed ? item.label : undefined}
        aria-label={item.label}
        aria-current={active ? "page" : undefined}
        className={cn(
          "flex items-center gap-3 rounded-md py-2 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
          "text-slate-300 hover:bg-[#1b2b4b] hover:text-white",
          collapsed ? "justify-center px-2" : isChild ? "px-3 text-[13px]" : "px-3",
          active && "bg-blue-700 text-white hover:bg-blue-800 hover:text-white",
        )}
      >
        {!isChild || collapsed ? <Icon className="size-4 shrink-0" /> : null}
        {!collapsed ? <span className="flex min-w-0 items-center gap-2"><span className="truncate">{item.label}</span>{item.preview ? <span className="shrink-0 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-amber-800">Pratinjau</span> : null}</span> : item.preview ? <span className="sr-only">Pratinjau</span> : null}
      </Link>
    );
  }

  function renderGroup(item: NavItem) {
    const children = item.children ?? [];
    const Icon = ICONS[item.href] ?? Activity;
    const groupActive = children.some((child) => child.href === activeHref);
    const open = openGroups[item.label] ?? groupActive;
    return (
      <div key={item.label}>
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpenGroups((prev) => ({ ...prev, [item.label]: !open }))}
          className={cn(
            "flex w-full items-center gap-3 rounded-md px-3 py-2 text-left text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
            "text-slate-300 hover:bg-[#1b2b4b] hover:text-white",
            groupActive && "text-white",
          )}
        >
          <Icon className="size-4 shrink-0" />
          <span className="min-w-0 flex-1 truncate">{item.label}</span>
          <ChevronDown className={cn("size-4 shrink-0 transition-transform", open && "rotate-180")} />
        </button>
        {open ? <div className="mt-1 space-y-1 border-l border-white/10 pl-4 ml-5">{children.map((child) => renderLink(child, true))}</div> : null}
      </div>
    );
  }

  return (
    <nav className={cn("flex flex-1 flex-col gap-5 overflow-y-auto py-4 scrollbar-thin", collapsed ? "px-2" : "px-3")}>
      {sections.map((section) => (
        <div key={section.title}>
          {!collapsed ? <p className="mb-2 px-3 text-[11px] font-semibold uppercase tracking-[0.14em] text-slate-400">{section.title}</p> : <div className="mx-2 mb-2 h-px bg-white/10" aria-hidden="true" />}
          <div className="space-y-1">
            {section.items.map((item: NavItem) =>
              item.children && !collapsed ? renderGroup(item) : renderLink(item),
            )}
          </div>
        </div>
      ))}
    </nav>
  );
}

function UserMenu() {
  const [sessionsOpen, setSessionsOpen] = useState(false);
  const { session, logout, isLoggingOut } = useSession();
  if (!session) return null;
  const roles = session.permissions.roles;

  return (
    <>
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" className="gap-2 px-2">
          <span className="flex size-8 items-center justify-center rounded-full bg-primary/10 text-xs font-semibold text-primary">
            {session.user.full_name
              .split(" ")
              .slice(0, 2)
              .map((part) => part[0])
              .join("")
              .toUpperCase() || session.user.email[0].toUpperCase()}
          </span>
          <span className="hidden text-left sm:block">
            <span className="block max-w-40 truncate text-xs font-medium">{session.user.full_name}</span>
            <span className="block max-w-40 truncate text-xs text-muted-foreground">{session.user.email}</span>
          </span>
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-64">
        <div className="px-2 py-2">
          <p className="truncate text-sm font-medium">{session.user.full_name}</p>
          <p className="truncate text-xs text-muted-foreground">{session.user.email}</p>
          <div className="mt-2 flex flex-wrap gap-1">
            {roles.map((role) => (
              <Badge key={role} variant="secondary">
                {ROLE_LABELS[role] ?? role.replace(/_/g, " ")}
              </Badge>
            ))}
          </div>
          <p className="mt-2 text-xs text-muted-foreground">
            Cakupan: {session.permissions.scope ? titleizeScope(session.permissions.scope) : session.permissions.organization_id.slice(0, 8)}
          </p>
        </div>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => setSessionsOpen(true)}>Peramban dan sesi</DropdownMenuItem>
        <DropdownMenuItem destructive onSelect={() => logout()} disabled={isLoggingOut}>
          <LogOut /> {isLoggingOut ? "Keluar…" : "Keluar"}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
    {sessionsOpen && <BrowserSessions actor={session.permissions.user_id} close={() => setSessionsOpen(false)} logout={logout} />}
    </>
  );
}

function AccessDenied({ title = "Anda tidak memiliki akses ke bagian ini", description = "Peran akun Anda belum diberi izin untuk modul ini. Hubungi administrator jika hal ini tidak sesuai." }: { title?: string; description?: string }) {
  return (
    <div className="m-6 rounded-lg border border-dashed p-10 text-center">
      <ShieldCheck className="mx-auto size-8 text-muted-foreground" />
      <h1 className="mt-4 text-lg font-semibold">{title}</h1>
      <p className="mt-1 text-sm text-muted-foreground">{description}</p>
      <Button asChild className="mt-4">
        <Link href="/dashboard">Kembali ke ringkasan</Link>
      </Button>
    </div>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { session, isLoading } = useSession();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const allItems = flattenNavItems(NAV_SECTIONS.flatMap((section) => section.items));
  const currentHref = findActiveNavHref(pathname, NAV_SECTIONS.flatMap((section) => section.items));
  const currentItem = allItems.find((item) => item.href === currentHref);
  const previewEnabled = isPreviewFeatureEnabled();

  if (isLoading) {
    return (
      <div className="flex min-h-screen">
        <div className="hidden w-64 border-r p-4 lg:block">
          <Skeleton className="h-10 w-full" />
          <div className="mt-8 space-y-3">
            {Array.from({ length: 8 }).map((_, index) => (
              <Skeleton key={index} className="h-8 w-full" />
            ))}
          </div>
        </div>
        <div className="flex-1 p-6">
          <Skeleton className="h-8 w-64" />
          <div className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {Array.from({ length: 4 }).map((_, index) => (
              <Skeleton key={index} className="h-28" />
            ))}
          </div>
        </div>
      </div>
    );
  }

  if (!session) return null;

  if (!canAccessNavHref(pathname, session.permissions)) {
    return <AccessDenied />;
  }
  if (currentItem?.preview && !previewEnabled) {
    return <AccessDenied title="Fitur pratinjau dinonaktifkan" description="Modul ini belum diaktifkan untuk penggunaan produksi." />;
  }

  const currentLabel =
    flattenNavItems(NAV_SECTIONS.flatMap((section) => section.items)).find((item) => item.href === pathname)?.label ??
    "Ruang kerja";
  const scopeLabel = session.permissions.is_super_admin
    ? "Semua organisasi"
    : session.permissions.scope
      ? titleizeScope(session.permissions.scope)
      : session.permissions.organization_ids.length > 1
        ? `${session.permissions.organization_ids.length} organisasi`
        : "Cakupan organisasi";
  return (
    <div className="min-h-screen">
        <aside className={cn("fixed inset-y-0 left-0 z-40 hidden flex-col border-r border-[#263858] bg-[#111d35] text-white shadow-xl transition-[width] duration-200 lg:flex", collapsed ? "w-20" : "w-64")}>
          <div className={cn("flex h-20 items-center border-b border-white/10", collapsed ? "justify-center px-2" : "gap-3 px-5")}>
            <div className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-blue-600 text-white shadow-lg shadow-blue-950/30">
            <Fingerprint className="size-5" />
          </div>
            {!collapsed ? <div><p className="text-base font-bold leading-tight tracking-tight">Smart Attendance</p><p className="text-[11px] font-medium tracking-wide text-slate-400">Workforce Management</p></div> : null}
        </div>
        <NavLinks collapsed={collapsed} />
          <div className="space-y-2 border-t border-white/10 p-2">
            {!collapsed ? <div className="rounded-lg bg-white/[0.07] px-3 py-2 text-xs text-slate-300"><p className="font-semibold text-white">Cakupan</p><p className="mt-0.5">{scopeLabel}</p></div> : null}
            <Button variant="ghost" size="sm" className={cn("w-full text-slate-300 hover:bg-white/10 hover:text-white", collapsed ? "px-0" : "justify-start")} onClick={() => setCollapsed((v) => !v)} aria-label={collapsed ? "Perluas menu" : "Ciutkan menu"}>
            {collapsed ? <ChevronRight className="size-4" /> : <ChevronLeft className="size-4" />}
            {!collapsed ? "Ciutkan menu" : null}
          </Button>
        </div>
      </aside>

      {mobileOpen ? (
        <div className="fixed inset-0 z-50 lg:hidden">
          <button
            type="button"
            aria-label="Tutup navigasi"
            className="absolute inset-0 bg-black/50"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="absolute inset-y-0 left-0 flex w-72 flex-col border-r border-[#263858] bg-[#111d35] text-white shadow-xl">
            <div className="flex h-20 items-center justify-between border-b border-white/10 px-5">
              <div className="flex items-center gap-3">
                <div className="flex size-10 items-center justify-center rounded-xl bg-blue-600 text-white">
                  <Fingerprint className="size-5" />
                </div>
                <p className="text-sm font-semibold">Smart Attendance</p>
              </div>
              <Button variant="ghost" size="icon" className="text-slate-200 hover:bg-white/10 hover:text-white" onClick={() => setMobileOpen(false)}>
                <X /> <span className="sr-only">Tutup</span>
              </Button>
            </div>
            <NavLinks onNavigate={() => setMobileOpen(false)} />
          </aside>
        </div>
      ) : null}

      <div className={cn(collapsed ? "lg:pl-20" : "lg:pl-64", "transition-[padding] duration-200")}>
        <header className="sticky top-0 z-30 flex h-20 items-center gap-3 border-b border-slate-200 bg-white/95 px-4 backdrop-blur sm:px-6">
          <Button
            variant="ghost"
            size="icon"
            className="lg:hidden"
            onClick={() => setMobileOpen(true)}
          >
            <Menu /> <span className="sr-only">Buka navigasi</span>
          </Button>
          <div className="min-w-0 flex-1">
            <p className="truncate text-base font-semibold text-slate-900">{pathname === "/dashboard" ? "Ruang kerja" : currentLabel}</p>
            <p className="hidden truncate text-xs text-muted-foreground sm:block">
              {scopeLabel}
              {pathname !== "/dashboard" && session.permissions.office_ids.length ? ` · ${session.permissions.office_ids.length} lokasi` : ""}
            </p>
          </div>
          <GlobalSearch />
          <UserMenu />
        </header>
        <main className="mx-auto w-full max-w-[1600px] p-4 sm:p-6 lg:p-7">{children}</main>
      </div>
    </div>
  );
}
