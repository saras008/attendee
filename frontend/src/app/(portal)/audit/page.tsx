"use client";

import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { useMemo, useState } from "react";

import { DataTable, type DataTableColumn } from "@/components/shared/data-table";
import { OrganizationPicker } from "@/components/shared/entity-pickers";
import { ListControls, useListPage } from "@/components/shared/list-controls";
import { PageHeader } from "@/components/shared/page-header";
import { Pagination } from "@/components/shared/pagination";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Alert, EmptyState, LoadingBlock } from "@/components/ui/feedback";
import { Input } from "@/components/ui/input";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import { api } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { AuditLogItem, Paginated } from "@/lib/api/types";
import { humanizeAuditAction, humanizeResourceType } from "@/lib/audit";
import { formatDateTime } from "@/lib/utils";
import { formatAuditValue, formatField } from "./format-audit";

type AuditRow = AuditLogItem;

function diffKeys(before: Record<string, unknown> | null | undefined, after: Record<string, unknown> | null | undefined) {
  const keys = Array.from(new Set([...Object.keys(before ?? {}), ...Object.keys(after ?? {})])).sort();
  return keys
    .map((k) => ({ key: k, before: before?.[k], after: after?.[k] }))
    .filter((r) => JSON.stringify(r.before) !== JSON.stringify(r.after));
}

function JsonBlock({ value }: { value: unknown }) {
  if (value === null || value === undefined) return <p className="text-xs text-muted-foreground">—</p>;
  return <pre className="max-h-56 overflow-auto rounded-md bg-muted p-2 text-xs whitespace-pre-wrap break-all">{JSON.stringify(value, null, 2)}</pre>;
}

export default function AuditPage() {
  const {page,setPage,size,setSize} = useListPage(25);
  const [sort,setSort] = useState("desc");
  const [action, setAction] = useState("");
  const [resourceType, setResourceType] = useState("");
  const [organizationId, setOrganizationId] = useState("");
  const [selected, setSelected] = useState<AuditRow | null>(null);
  const actionDebounced = useDebouncedValue(action);
  const typeDebounced = useDebouncedValue(resourceType);

  const query = useQuery({
    queryKey: ["audit", page, size, sort, actionDebounced, typeDebounced, organizationId],
    queryFn: () =>
      api.get<Paginated<AuditLogItem>>(endpoints.audit.list, {
        params: {
          page,
          page_size: size, sort_dir: sort,
          action: actionDebounced || undefined,
          resource_type: typeDebounced || undefined,
          organization_id: organizationId || undefined,
        },
      }),
  });

  const columns: DataTableColumn<AuditRow>[] = [
    { key: "created_at", header: "Waktu", cell: (row) => formatDateTime(row.created_at) },
    {
      key: "action",
      header: "Tindakan",
      cell: (row) => (
        <div>
          <p className="font-medium">{humanizeAuditAction(row.action)}</p>
          <p className="text-xs text-muted-foreground">{row.action}</p>
        </div>
      ),
    },
    {
      key: "resource",
      header: "Objek",
      cell: (row) => (
        <div>
          <p>{row.resource_label ?? humanizeResourceType(row.resource_type)}</p>
          <p className="text-xs text-muted-foreground">{humanizeResourceType(row.resource_type)}{row.resource_id ? ` · ${row.resource_id.slice(0, 8)}` : ""}</p>
        </div>
      ),
    },
    {
      key: "actor",
      header: "Pelaku",
      cell: (row) => row.actor_name ? (
        <div>
          <p>{row.actor_name}</p>
          <p className="text-xs text-muted-foreground">{row.actor_email ?? row.actor_id?.slice(0, 8)}</p>
        </div>
      ) : row.actor_id ? <span className="font-mono text-xs">{row.actor_id.slice(0, 8)}</span> : "—",
    },
    { key: "organization", header: "Organisasi", cell: (row) => row.organization_name ?? <span className="font-mono text-xs">{row.organization_id.slice(0, 8)}</span> },
    {
      key: "details",
      header: "",
      cell: (row) => <Button size="sm" variant="ghost" onClick={() => setSelected(row)}>Rincian</Button>,
      className: "w-24",
    },
  ];

  const changes = useMemo(() => diffKeys(selected?.before_data, selected?.after_data), [selected]);

  return (
    <div className="space-y-4 animate-fade-in">
      <PageHeader
        title="Log audit"
        description="Buka rincian untuk melihat data sebelum dan sesudah perubahan."
      />

      <Card>
        <CardContent className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="relative">
              <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                className="pl-9"
                placeholder="Filter tindakan"
                aria-label="Filter tindakan"
                value={action}
                onChange={(event) => {
                  setAction(event.target.value);
                  setPage(1);
                }}
              />
            </div>
            <Input
              placeholder="Jenis objek"
              aria-label="Jenis objek"
              value={resourceType}
              onChange={(event) => {
                setResourceType(event.target.value);
                setPage(1);
              }}
            />
            <OrganizationPicker
              value={organizationId}
              onChange={(value) => {
                setOrganizationId(value);
                setPage(1);
              }}
              placeholder="Semua organisasi"
              ariaLabel="Filter organisasi"
            />
          </div>
          <ListControls size={size} sort={sort} choices={{desc:"Terbaru",asc:"Terlama"}}
            onSize={value => {setSize(value);setPage(1);}}
            onSort={value => {setSort(value);setPage(1);}}
            reset={() => {setAction("");setResourceType("");setOrganizationId("");setPage(1);setSort("desc");}} />
          <div className="flex flex-wrap gap-2 text-xs text-muted-foreground">
            <span>Filter aktif</span>
            {action ? <span className="rounded-full bg-muted px-2 py-1">Tindakan · {action}</span> : null}
            {resourceType ? <span className="rounded-full bg-muted px-2 py-1">Objek · {resourceType}</span> : null}
            {organizationId ? <span className="rounded-full bg-muted px-2 py-1">Organisasi dipilih</span> : null}
            {!action && !resourceType && !organizationId ? <span>Tidak ada</span> : null}
          </div>
        </CardContent>
      </Card>

      {query.isError ? (
        <Alert variant="destructive">
          <div className="space-y-2">
            <p>{(query.error as Error).message}</p>
            <Button size="sm" variant="outline" onClick={() => query.refetch()}>Coba lagi</Button>
          </div>
        </Alert>
      ) : query.isPending ? (
        <LoadingBlock label="Memuat kejadian audit…" />
      ) : query.data?.items.length ? (
        <div className="space-y-3">
          <Card>
            <CardContent className="p-0">
              <DataTable columns={columns} data={query.data.items} getRowId={(row) => row.id} />
            </CardContent>
          </Card>
          <Pagination result={query.data} page={page} onPageChange={setPage} />
        </div>
      ) : (
        <Card>
          <CardContent>
            <EmptyState title={action || resourceType || organizationId ? "Tidak ada kejadian yang cocok" : "Belum ada kejadian audit"} description="Periksa filter dan halaman yang dipilih." />
          </CardContent>
        </Card>
      )}

      <Dialog open={Boolean(selected)} onOpenChange={(open) => !open && setSelected(null)}>
        <DialogContent className="max-w-3xl">
          <DialogHeader>
            <DialogTitle>{selected ? humanizeAuditAction(selected.action) : "Audit details"}</DialogTitle>
            <DialogDescription>
              {selected ? `${humanizeResourceType(selected.resource_type)} · ${formatDateTime(selected.created_at)}` : ""}
            </DialogDescription>
          </DialogHeader>
          {selected ? (
            <div className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-2 text-sm">
                <div><p className="text-muted-foreground">Actor</p><p className="font-medium">{selected.actor_name ?? "—"}</p><p className="font-mono text-xs break-all text-muted-foreground">{selected.actor_email ?? selected.actor_id ?? "—"}</p></div>
                <div><p className="text-muted-foreground">Resource</p><p className="font-medium">{selected.resource_label ?? humanizeResourceType(selected.resource_type)}</p>{selected.resource_id ? <p className="text-xs text-muted-foreground">Referensi: {selected.resource_id.slice(0, 8)}</p> : null}</div>
                <div><p className="text-muted-foreground">Organization</p><p className="font-medium">{selected.organization_name ?? "—"}</p></div>
                {selected.request_id && <div><p className="text-muted-foreground">ID permintaan</p>
                  <p className="break-all font-mono text-xs">{selected.request_id}</p>
                  <p>{selected.category === "security" ? "Keamanan" : "Bisnis"} · {selected.result ?? "Tercatat"}</p></div>}
                <div><p className="text-muted-foreground">IP address</p><p className="font-mono text-xs break-all">{selected.ip_address ?? "—"}</p></div>
              </div>
              <div>
                <p className="mb-2 text-sm font-medium">Changed fields</p>
                {changes.length ? (
                  <div className="overflow-auto rounded-md border">
                    <table className="w-full text-xs">
                      <thead className="bg-muted/50"><tr><th className="p-2 text-left">Informasi</th><th className="p-2 text-left">Sebelum</th><th className="p-2 text-left">Sesudah</th></tr></thead>
                      <tbody>
                        {changes.map((c) => (
                          <tr key={c.key} className="border-t align-top">
                            <td className="p-2 font-medium">{formatField(c.key)}</td>
                            <td className="p-2 whitespace-pre-wrap break-words">{formatAuditValue(c.before, selected.reference_labels)}</td>
                            <td className="p-2 whitespace-pre-wrap break-words">{formatAuditValue(c.after, selected.reference_labels)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : <p className="text-sm text-muted-foreground">No field-level diff available.</p>}
              </div>
              <details className="rounded-md border p-3">
                <summary className="cursor-pointer text-sm font-medium">Data teknis</summary>
                <div className="mt-3 grid gap-3 sm:grid-cols-2">
                  <div><p className="mb-1 text-sm font-medium">Before</p><JsonBlock value={selected.before_data} /></div>
                  <div><p className="mb-1 text-sm font-medium">After</p><JsonBlock value={selected.after_data} /></div>
                </div>
              </details>
            </div>
          ) : null}
        </DialogContent>
      </Dialog>
    </div>
  );
}
