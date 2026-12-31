"use client";

import { WorkspaceButton, WorkspaceContext, useWorkspace, useOptions } from "./workspace";
import { sidebar } from "@/lib/workspace";
import { Dialog, DialogContent, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import Image from "next/image";
import { PhotoNotice } from "./photo-notice";
import { BackupNotice } from "./backup-notice";
import { BrowserSessions, MonitorScreen } from "@/components/settings/browser-sessions";

import {
  Activity,
  BarChart3,
  Building2,
  ChevronDown,
  ChevronLeft,
  CalendarCheck,
  ChevronRight,
  ClipboardList,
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
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useMemo, useState, type ReactNode } from "react";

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
  moduleHref,
  moduleTabs,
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
  "/database-backups": HardDrive,
  "/system-health": HeartPulse,
  "/storage-settings": HardDrive,
};

function NavLinks({ onNavigate, collapsed = false }: { onNavigate?: () => void; collapsed?: boolean }) {
  const { session } = useSession();
  const pathname = usePathname();
  const options = useOptions();
  const sections = useMemo(() => sidebar(visibleNavigation(session?.permissions), options?.favorites ?? []), [session, options]);
  const activeHref = useMemo(
    () => findActiveNavHref(moduleHref(pathname), sections.flatMap((section) => section.items)),
    [pathname, sections],
  );
  const [openGroups, setOpenGroups] = useState<Record<string, boolean>>({});

  function renderLink(item: NavItem, isChild = false) {
    const Icon = ICONS[item.href] ?? Activity;
    const active = item.href === activeHref;
    return (
      <Link
        key={item.href}
        href={item.href}
        onClick={onNavigate}
        data-tooltip={collapsed ? item.label : undefined}
        aria-label={item.label}
        aria-current={active ? "page" : undefined}
        className={cn(
          "flex items-center gap-3 rounded-[4px] py-2 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#98d0ff] focus-visible:ring-offset-2 focus-visible:ring-offset-[#132b47]",
          "text-[#cfdeef] hover:bg-white/[0.07] hover:text-white",
          collapsed ? "justify-center px-2" : isChild ? "px-3 text-[13px]" : "px-3",
          active && "bg-info-soft text-ink hover:bg-white hover:text-ink",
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
            "flex w-full items-center gap-3 rounded-[4px] px-3 py-2 text-left text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#98d0ff] focus-visible:ring-offset-2 focus-visible:ring-offset-[#132b47]",
            "text-[#cfdeef] hover:bg-white/[0.07] hover:text-white",
            groupActive && "text-white",
          )}
        >
          <Icon className="size-4 shrink-0" />
          <span className="min-w-0 flex-1 truncate">{item.label}</span>
          <ChevronDown className={cn("size-4 shrink-0 transition-transform", open && "rotate-180")} />
        </button>
        {open ? <div className="ml-4 mt-1 space-y-1 border-l border-white/10 pl-3">{children.map((child) => renderLink(child, true))}</div> : null}
      </div>
    );
  }

  return (
    <nav aria-label="Navigasi utama" className={cn("flex flex-1 flex-col gap-5 overflow-y-auto py-4 scrollbar-thin", collapsed ? "px-2" : "px-3")}>
      {sections.map((section) => (
        <div key={section.title}>
          {!collapsed ? <p className="mb-1.5 px-3 text-xs font-medium text-[#9db6d2]">{section.title}</p> : <div className="mx-2 mb-2 h-px bg-white/10" aria-hidden="true" />}
          <div className="space-y-1">
            {section.items.map((item: NavItem) =>
              item.children ? collapsed ? item.children.map(child => renderLink(child)) : renderGroup(item) : renderLink(item),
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
          <span className="flex size-8 items-center justify-center rounded-[4px] bg-primary text-xs font-semibold text-white">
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
        <DropdownMenuItem onSelect={() => setSessionsOpen(true)}>Pusat keamanan</DropdownMenuItem>
        <DropdownMenuItem destructive onSelect={() => logout()} disabled={isLoggingOut}>
          <LogOut /> {isLoggingOut ? "Keluar…" : "Keluar"}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
    {sessionsOpen && <BrowserSessions supervisor={roles.includes("supervisor") && !roles.includes("hr_admin") && !session.permissions.is_super_admin} canMonitor={session.permissions.permissions["dashboard.read"]} actor={session.permissions.user_id} close={() => setSessionsOpen(false)} logout={logout} />}
    </>
  );
}

function AccessDenied({ title = "Anda tidak memiliki akses ke bagian ini", description = "Peran akun Anda belum diberi izin untuk modul ini. Hubungi administrator jika hal ini tidak sesuai." }: { title?: string; description?: string }) {
  return (
    <div className="m-6 rounded-[4px] border border-dashed border-line bg-paper-2 p-10 text-center">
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
  const { session, isLoading, logout } = useSession();
  const [maintenance, setMaintenance] = useState(false);
  useEffect(() => {
    const show = () => setMaintenance(true);
    window.addEventListener("sa:maintenance", show);
    return () => window.removeEventListener("sa:maintenance", show);
  }, []);
  const workspace = useWorkspace();
  const options = workspace.isError ? undefined : workspace.data?.options;
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const allItems = flattenNavItems(NAV_SECTIONS.flatMap((section) => section.items));
  const currentHref = findActiveNavHref(pathname, NAV_SECTIONS.flatMap((section) => section.items));
  const currentItem = allItems.find((item) => item.href === currentHref);
  const previewEnabled = isPreviewFeatureEnabled();

  if (maintenance) {
    return <main className="mx-auto max-w-lg space-y-4 p-10" role="status">
      <h1 className="text-xl font-semibold">Pemeliharaan database</h1>
      <p>Aktivitas dihentikan sementara selama pemulihan. Setelah selesai, silakan masuk kembali.</p>
      <button className="underline" onClick={() => window.location.reload()}>Periksa kembali</button>
    </main>;
  }
  if (isLoading) {
    return (
      <div className="flex min-h-screen">
        <div className="hidden w-64 border-r border-line bg-paper-2 p-4 lg:block">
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

  if (session.user.monitor_only) return <MonitorScreen actor={session.user.id} logout={logout} />;
  if (!canAccessNavHref(pathname, session.permissions)) {
    return <AccessDenied />;
  }
  if (currentItem?.preview && !previewEnabled) {
    return <AccessDenied title="Fitur pratinjau dinonaktifkan" description="Modul ini belum diaktifkan untuk penggunaan produksi." />;
  }

  const tabs = moduleTabs(pathname, session.permissions);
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
    <WorkspaceContext.Provider value={options}>
    <div className="min-h-screen">
      <a href="#konten" className="sr-only focus:not-sr-only focus:fixed focus:z-50 focus:bg-white focus:p-3">Lewati navigasi</a>
        <aside className={cn("fixed inset-y-0 left-0 z-40 hidden flex-col border-r border-[#294765] bg-ink text-white transition-[width] duration-200 lg:flex", collapsed ? "w-20" : "w-64")}>
          <div className={cn("flex h-16 items-center border-b border-white/10", collapsed ? "justify-center px-2" : "gap-3 px-5")}>
            <Image src="/grm.png" alt="" width={36} height={36} className="shrink-0 rounded-full bg-white" />
            {!collapsed ? <div><p className="font-display text-[1.35rem] font-semibold leading-none tracking-[0.01em]">GRM attendance</p><p className="mt-1 text-[11px] font-medium text-[#9db6d2]">Operasional tenaga kerja</p></div> : null}
          </div>
          <NavLinks collapsed={collapsed} />
          <div className="space-y-2 border-t border-white/10 p-2">
            {!collapsed ? <div className="rounded-[4px] border border-white/10 bg-white/[0.04] px-3 py-2 text-xs text-[#cfdeef]"><p className="font-semibold text-white">Cakupan</p><p className="mt-0.5">{scopeLabel}</p></div> : null}
            <Button variant="ghost" size="sm" className={cn("w-full text-[#cfdeef] hover:bg-white/10 hover:text-white", collapsed ? "px-0" : "justify-start")} onClick={() => setCollapsed((v) => !v)} aria-label={collapsed ? "Perluas menu" : "Ciutkan menu"}>
            {collapsed ? <ChevronRight className="size-4" /> : <ChevronLeft className="size-4" />}
            {!collapsed ? "Ciutkan menu" : null}
          </Button>
        </div>
      </aside>

      <div className={cn(collapsed ? "lg:pl-20" : "lg:pl-64", "transition-[padding] duration-200")}>
        <header className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b border-line bg-paper-2/95 px-4 backdrop-blur sm:px-6">
          <Dialog open={mobileOpen} onOpenChange={setMobileOpen}>
            <DialogTrigger asChild><Button variant="ghost" size="icon" className="lg:hidden">
              <Menu /> <span className="sr-only">Buka navigasi</span>
            </Button></DialogTrigger>
            <DialogContent aria-describedby={undefined} className="left-0 top-0 flex h-dvh max-h-dvh w-72 max-w-full translate-x-0 translate-y-0 flex-col rounded-none bg-ink p-0 text-white">
              <DialogTitle className="px-5 pt-5">GRM attendance</DialogTitle>
              <NavLinks onNavigate={() => setMobileOpen(false)} />
            </DialogContent>
          </Dialog>
          <div className="min-w-0 flex-1">
            <p className="truncate font-display text-[1.2rem] font-semibold leading-none text-ink">{pathname === "/dashboard" ? "Ruang kerja" : currentLabel}</p>
            <p className="mt-1 hidden truncate text-xs text-ops-muted sm:block">
              {scopeLabel}
              {pathname !== "/dashboard" && session.permissions.office_ids.length ? ` · ${session.permissions.office_ids.length} lokasi` : ""}
            </p>
          </div>
          <GlobalSearch />
          <WorkspaceButton />
          <UserMenu />
        </header>
        <main id="konten" tabIndex={-1} className={cn("mx-auto w-full max-w-[1600px] p-4 sm:p-6 lg:p-7",options?.compact && "[&_td]:py-1! [&_th]:py-1!")}>
          {tabs.length > 0 && (
            <nav aria-label="Halaman modul" className="mb-5 flex flex-wrap gap-x-5 border-b border-line">
              {tabs.map((item) => (
                <Link key={item.href} href={item.href}
                  aria-current={(currentItem?.activeTab ?? pathname) === item.href ? "page" : undefined}
                  className="border-b-2 border-transparent py-2 text-sm text-ops-muted hover:text-ink aria-[current=page]:border-primary aria-[current=page]:font-semibold aria-[current=page]:text-primary">
                  {item.label}
                </Link>
              ))}
            </nav>
          )}
          {session?.permissions.permissions["reports.photo_backup"] && <BackupNotice user={session.permissions.user_id} />}
          {session?.permissions.permissions["reports.photo_export"] && (
            <PhotoNotice user={session.permissions.user_id} />
          )}
          {children}
        </main>
      </div>
    </div>
    </WorkspaceContext.Provider>
  );
}
