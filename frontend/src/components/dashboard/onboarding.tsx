"use client";

import { CheckCircle2, Circle, ListChecks, Sparkles } from "lucide-react";
import Link from "next/link";
import { useSyncExternalStore } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import type { DashboardData } from "@/lib/api/types";
import { type DashboardFilters, withDashboardContext } from "@/lib/dashboard-context";

const VERSION = "dashboard-onboarding-v1";

function key(userId: string) {
  return `smart-attendance:onboarding:${userId}:${VERSION}`;
}

function subscribe(listener: () => void) {
  window.addEventListener("smart-attendance:onboarding", listener);
  return () => window.removeEventListener("smart-attendance:onboarding", listener);
}

export function DashboardOnboarding({
  userId,
  data,
  filters,
}: {
  userId: string;
  data: DashboardData;
  filters: DashboardFilters;
}) {
  const dismissed = useSyncExternalStore(
    subscribe,
    () => window.localStorage.getItem(key(userId)) ?? "",
    () => "done",
  );
  const open = dismissed !== "done";

  function dismiss() {
    window.localStorage.setItem(key(userId), "done");
    window.dispatchEvent(new Event("smart-attendance:onboarding"));
  }

  const topActions = data.action_queue.slice(0, 3);
  const checklist = [
    { label: "Tambahkan dan aktifkan lokasi operasional", done: data.organization_overview.some((item) => item.offices > 0), href: "/offices" },
    { label: "Masukkan personel dan penempatan lokasi", done: data.attendance.total_employees > 0, href: "/employees" },
    { label: "Lengkapi akses pengguna dan peran", done: data.view === "employee" || data.attendance.active_employees > 0, href: "/settings" },
  ];

  return (
    <Dialog open={open} onOpenChange={(next) => { if (!next) dismiss(); }}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Sparkles className="size-5 text-primary" aria-hidden="true" />
            Mulai dengan tiga prioritas
          </DialogTitle>
          <DialogDescription>
            Ringkasan menampilkan masalah yang perlu ditindaklanjuti lebih dahulu. Grafik dan detail inventaris berada setelahnya.
          </DialogDescription>
        </DialogHeader>

        <div className="grid gap-4 md:grid-cols-2">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-base"><ListChecks className="size-4" />Prioritas saat ini</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {topActions.length ? topActions.map((item) => (
                <Link key={item.key} href={withDashboardContext(item.href, filters)} onClick={dismiss} className="block rounded-md border p-3 hover:bg-muted/40">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium">{item.title}</span>
                    <Badge variant={item.severity === "critical" ? "danger" : "warning"}>{item.count}</Badge>
                  </div>
                  <p className="mt-1 text-xs text-muted-foreground">{item.impact}</p>
                </Link>
              )) : (
                <p className="text-sm text-muted-foreground">Tidak ada item mendesak dalam cakupan saat ini.</p>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-base">Checklist tenant</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {checklist.map((item) => (
                <Link key={item.label} href={item.href} className="flex items-start gap-2 rounded-md p-2 text-sm hover:bg-muted/40">
                  {item.done ? <CheckCircle2 className="mt-0.5 size-4 text-emerald-600" /> : <Circle className="mt-0.5 size-4 text-muted-foreground" />}
                  <span>{item.label}</span>
                </Link>
              ))}
            </CardContent>
          </Card>
        </div>

        <DialogFooter>
          <Button onClick={dismiss}>Mulai gunakan ringkasan</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
