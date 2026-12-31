"use client";

import { useQuery } from "@tanstack/react-query";
import { LoaderCircle, Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";

import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { useSession } from "@/hooks/use-session";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { SearchResultItem } from "@/lib/api/types";
import { canAccessNavHref, flattenNavItems, NAV_SECTIONS } from "@/lib/auth/permissions";

export function GlobalSearch() {
  const { session } = useSession();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const debounced = useDebouncedValue(q.trim(), 300);
  const pageItems = useMemo(() => {
  const allowed = flattenNavItems(NAV_SECTIONS.flatMap((s) => s.items)).filter((i) => canAccessNavHref(i.href, session?.permissions));
    const query = q.trim().toLowerCase();
    if (!query) return allowed.slice(0, 6);
    return allowed.filter((i) => `${i.label} ${i.keywords ?? ""} ${i.href}`.toLowerCase().includes(query));
  }, [q, session]);

  const dataQuery = useQuery({
    queryKey: ["global-search", debounced],
    queryFn: () => api.get<{ items: SearchResultItem[] }>(endpoints.search, { params: { q: debounced, limit: 5 } }),
    enabled: open && debounced.length >= 2,
    staleTime: 30_000,
  });

  function go(href: string) {
    setOpen(false); setQ(""); router.push(href);
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="hidden h-9 w-full max-w-xs items-center gap-2 rounded-[3px] border border-line bg-white px-3 text-[13px] text-ops-muted shadow-none transition-colors hover:border-[#b9c3b8] hover:text-ink sm:flex"
        aria-label="Buka pencarian"
      >
        <Search className="size-4" /> Cari halaman atau data…
      </button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Pencarian</DialogTitle>
            <DialogDescription>Cari halaman, personel, lokasi, organisasi, divisi, atau jabatan dalam cakupan Anda.</DialogDescription>
          </DialogHeader>
          <Input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder="Cari nama, nomor, atau kode..." aria-label="Pencarian global" />
          <div className="max-h-80 overflow-auto -mx-1 px-1 space-y-3">
            <div>
              <p className="px-3 pb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">Halaman</p>
              {pageItems.length ? pageItems.map((item) => (
                <button key={item.href} type="button" className="flex w-full items-center justify-between rounded-md px-3 py-2 text-left text-sm hover:bg-accent" onClick={() => go(item.href)}>
                  <span>{item.label}</span><span className="text-xs text-muted-foreground">{item.href}</span>
                </button>
              )) : <p className="px-3 py-2 text-sm text-muted-foreground">Tidak ada halaman yang cocok.</p>}
            </div>
            <div>
              <p className="px-3 pb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">Data</p>
              {debounced.length < 2 ? (
                <p className="px-3 py-2 text-sm text-muted-foreground">Ketik minimal 2 karakter untuk mencari data.</p>
              ) : dataQuery.isPending ? (
                <div className="flex items-center gap-2 px-3 py-2 text-sm text-muted-foreground"><LoaderCircle className="size-4 animate-spin" /> Mencari…</div>
              ) : dataQuery.data?.items.length ? dataQuery.data.items.map((item) => (
                <button key={`${item.type}-${item.id}`} type="button" className="flex w-full items-center justify-between rounded-md px-3 py-2 text-left text-sm hover:bg-accent" onClick={() => go(item.href)}>
                  <div className="min-w-0"><p className="truncate">{item.label}</p><p className="truncate text-xs text-muted-foreground">{item.description}</p></div>
                  <span className="ml-2 shrink-0 rounded-full bg-muted px-2 py-0.5 text-[11px] capitalize">{item.type}</span>
                </button>
              )) : <p className="px-3 py-2 text-sm text-muted-foreground">Tidak ada data yang cocok dalam cakupan Anda.</p>}
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
