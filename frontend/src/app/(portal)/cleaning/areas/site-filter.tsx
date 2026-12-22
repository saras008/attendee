"use client";

import { Search } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { EntitySelect } from "@/components/shared/entity-select";
import { Input } from "@/components/ui/input";

export function CleaningSiteFilter({ client, setClient, site, setSite }: {
  client: string; setClient: (value: string) => void; site: string; setSite: (value: string) => void;
}) {
  const term = useDebouncedValue(client.trim());
  const selected = useQuery({
    queryKey: ["cleaning", "site-label", site],
    enabled: Boolean(site),
    queryFn: () => api.get<{ name: string }>(endpoints.offices.detail(site)),
    staleTime: 60_000,
  });
  return <div className="flex flex-wrap items-center gap-2">
    <div className="relative">
      <Search aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-500" />
      <Input aria-label="Filter klien kebersihan" placeholder="Cari klien kebersihan" className="w-56 bg-white pl-9" maxLength={100}
      value={client} onChange={(event) => { setClient(event.target.value); setSite(""); }} />
    </div>
    <EntitySelect endpoint="cleaning/site-options" ariaLabel="Pilih site klien" placeholder="Pilih site"
      searchPlaceholder="Cari nama atau kode site" className="w-52" params={{ client: term || undefined }}
      value={site} valueLabel={selected.data?.name} onChange={setSite} mapItem={(row: { id: string; name: string; code: string; readiness: string }) => ({
        value: row.id, label: row.name, description: `${row.code} · ${({
          no_area: "Belum ada area", no_checklist: "Belum ada checklist",
          no_assignment: "Belum ada penugasan hari ini", assigned: "Ada penugasan hari ini",
        } as Record<string, string>)[row.readiness] ?? "Tinjau penugasan"}`,
      })} />
  </div>;
}
