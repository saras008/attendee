"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";

import { PageHeader } from "@/components/shared/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { EmptyState, LoadingBlock } from "@/components/ui/feedback";
import { Textarea } from "@/components/ui/textarea";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api/client";
import { fetchOffsetList } from "@/lib/api/offset-list";
import { endpoints } from "@/lib/api/endpoints";

interface LeaveRequest {
  id: string;
  employee_id: string;
  leave_type: string;
  start_date: string;
  end_date: string;
  days: number;
  reason: string | null;
  status: string;
  decided_at: string | null;
  decision_note: string | null;
  employee_name: string | null;
  review_stage: "supervisor" | "hr" | null;
  can_decide: boolean;
  can_receive_sick_proof?: boolean;
  sick_received_at?: string | null;
  has_supervisor: boolean;
  supervisor_note: string | null;
}

const STATUS_FILTERS: Array<{ value: string; label: string }> = [
  { value: "pending", label: "Semua Menunggu" },
  { value: "supervisor", label: "Menunggu Atasan" },
  { value: "hr", label: "Menunggu HRD" },
  { value: "approved", label: "Disetujui" },
  { value: "rejected", label: "Ditolak" },
  { value: "cancelled", label: "Dibatalkan" },
  { value: "", label: "Semua" },
];

const STATUS_STYLES: Record<string, { label: string; className: string }> = {
  pending: { label: "Menunggu", className: "bg-amber-100 text-amber-800" },
  approved: { label: "Disetujui", className: "bg-emerald-100 text-emerald-800" },
  rejected: { label: "Ditolak", className: "bg-rose-100 text-rose-800" },
  cancelled: { label: "Dibatalkan", className: "bg-slate-100 text-slate-700" },
};

const LEAVE_TYPE_LABELS: Record<string, string> = {
  annual: "Cuti tahunan",
  sick: "Sakit",
  permission: "Izin",
};

function formatDate(value: string): string {
  return new Date(`${value}T00:00:00`).toLocaleDateString("id-ID", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

export default function LeaveRequestsPage() {
  return <Suspense fallback={<LoadingBlock label="Memuat cuti…" />}><LeaveFilters /></Suspense>;
}

function LeaveFilters() {
  const params = useSearchParams();
  const stage = params.get("stage");
  return <LeaveRequests key={params.toString()} stage={stage === "supervisor" || stage === "hr" ? stage : "pending"}
    selectedId={params.get("request")} />;
}

function LeaveRequests({ stage, selectedId }: { stage: string; selectedId: string | null }) {
  const [statusFilter, setStatusFilter] = useState(stage);
  const [action, setAction] = useState<{ request: LeaveRequest; decision: "approve" | "reject" } | null>(null);
  const [note, setNote] = useState("");
  const queryClient = useQueryClient();
  const { toast } = useToast();

  const requestsQuery = useQuery({
    queryKey: ["leave-requests", statusFilter],
    queryFn: () =>
      fetchOffsetList<LeaveRequest>(endpoints.leave.requests,
        statusFilter === "supervisor" || statusFilter === "hr"
          ? { review_stage: statusFilter }
          : { status: statusFilter || undefined },
      ),
    refetchInterval: 30_000,
  });
  const selectedQuery = useQuery({
    queryKey: ["leave-request", selectedId],
    queryFn: () => api.get<LeaveRequest>(`${endpoints.leave.requests}/${selectedId}`),
    enabled: Boolean(selectedId),
    retry: false,
  });

  const receipt = useMutation({
    mutationFn: (id: string) => api.post(`${endpoints.leave.requests}/${id}/proof-received`, {}),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["leave-requests"] });
      await queryClient.invalidateQueries({ queryKey: ["leave-request", selectedId] });
      toast({ title: "Penerimaan bukti dicatat", variant: "success" });
    },
    onError: () => toast({ title: "Penerimaan gagal dicatat. Muat ulang pengajuan.", variant: "error" }),
  });

  const decideMutation = useMutation({
    mutationFn: ({ id, decision, note }: { id: string; decision: "approve" | "reject"; note: string }) =>
      api.post<LeaveRequest>(decision === "approve" ? endpoints.leave.approve(id) : endpoints.leave.reject(id), {
        note: note.trim() || null,
      }),
    onSuccess: async (request, { decision }) => {
      toast({
        title: request.review_stage === "hr" ? "Pengajuan diteruskan ke HRD" :
          decision === "approve" ? "Cuti disetujui HRD" : "Pengajuan ditolak",
        variant: "success",
      });
      setAction(null);
      setNote("");
      await queryClient.invalidateQueries({ queryKey: ["leave-requests"] });
      await queryClient.invalidateQueries({ queryKey: ["leave-request", selectedId] });
      await queryClient.invalidateQueries({ queryKey: ["dashboard-summary"] });
    },
    onError: (error) => {
      toast({
        title: "Keputusan gagal disimpan",
        description: error instanceof ApiError ? error.message : "Coba lagi beberapa saat.",
        variant: "error",
      });
    },
  });

  const rows = requestsQuery.data ?? [];
  const selected = rows.find((item) => item.id === selectedId) ?? selectedQuery.data;
  const matchesFilter = selected && (!statusFilter || selected.status === statusFilter ||
    (selected.status === "pending" && selected.review_stage === statusFilter));
  const requests = matchesFilter ? [selected, ...rows.filter((item) => item.id !== selectedId)] : rows;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Cuti & Izin"
        description="Pengajuan cuti dan izin dari anggota tim yang menjadi tanggung jawab Anda."
      />

      <div className="flex flex-wrap gap-2" role="group" aria-label="Filter status pengajuan">
        {STATUS_FILTERS.map((filter) => (
          <Button
            key={filter.label}
            size="sm"
            variant={statusFilter === filter.value ? "default" : "outline"}
            aria-pressed={statusFilter === filter.value}
            onClick={() => setStatusFilter(filter.value)}
          >
            {filter.label}
          </Button>
        ))}
      </div>

      <Card>
        <CardContent className="p-0">
          {requestsQuery.isLoading ? (
            <LoadingBlock />
          ) : requestsQuery.isError ? (
            <EmptyState title="Data cuti tidak dapat dimuat" description="Periksa koneksi lalu muat ulang halaman." />
          ) : requests.length === 0 ? (
            <EmptyState title="Belum ada pengajuan" description="Tidak ada pengajuan cuti atau izin pada filter ini." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[720px] text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th scope="col" className="px-4 py-3 font-semibold">Karyawan</th>
                    <th scope="col" className="px-4 py-3 font-semibold">Jenis</th>
                    <th scope="col" className="px-4 py-3 font-semibold">Tanggal</th>
                    <th scope="col" className="px-4 py-3 font-semibold">Alasan</th>
                    <th scope="col" className="px-4 py-3 font-semibold">Status</th>
                    <th scope="col" className="px-4 py-3 font-semibold">Aksi</th>
                  </tr>
                </thead>
                <tbody>
                  {requests.map((request) => {
                    const status = STATUS_STYLES[request.status] ?? {
                      label: request.status,
                      className: "bg-slate-100 text-slate-700",
                    };
                    return (
                      <tr key={request.id} className={`border-b border-slate-100 align-top hover:bg-slate-50 ${request.id === selectedId ? "bg-blue-50" : ""}`}>
                        <td className="px-4 py-3 text-slate-800">
                          {request.employee_name ?? <span className="font-mono text-xs text-slate-500">{request.employee_id.slice(0, 8)}</span>}
                        </td>
                        <td className="px-4 py-3 text-slate-800">{LEAVE_TYPE_LABELS[request.leave_type] ?? request.leave_type}</td>
                        <td className="px-4 py-3 text-slate-700">
                          {formatDate(request.start_date)}
                          {request.end_date !== request.start_date ? ` – ${formatDate(request.end_date)}` : ""}
                          <span className="ml-1 text-xs text-slate-500">({request.days} hari)</span>
                        </td>
                        <td className="max-w-xs px-4 py-3 text-slate-700">{request.reason ?? "—"}</td>
                        <td className="px-4 py-3">
                          <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${status.className}`}>
                            {request.review_stage === "hr" ? "Menunggu HRD" :
                              request.review_stage === "supervisor" ? "Menunggu atasan" : status.label}
                          </span>
                          {request.review_stage === "supervisor" && request.has_supervisor === false && (
                            <p className="mt-1 text-xs text-slate-600">Tetapkan atasan langsung di profil karyawan.</p>
                          )}
                          {request.supervisor_note && request.supervisor_note !== request.decision_note && (
                            <p className="mt-1 text-xs text-slate-600">Catatan atasan · {request.supervisor_note}</p>
                          )}
                          {request.decision_note && <p className="mt-1 text-xs text-slate-600">Catatan keputusan · {request.decision_note}</p>}
                        </td>
                        <td className="px-4 py-3">
                          {request.sick_received_at && <p>Bukti diterima {new Date(request.sick_received_at).toLocaleDateString("id-ID")}</p>}
                          {request.can_receive_sick_proof && (
                            <Button variant="outline" disabled={receipt.isPending} onClick={() => {
                              if (window.confirm("Bukti sakit sudah diterima HR? Pencatatan ini tidak menyetujui pengajuan.")) receipt.mutate(request.id);
                            }}>Catat penerimaan bukti</Button>
                          )}
                          {request.can_decide ? (
                            <div className="flex gap-2">
                              <Button
                                size="sm"
                                disabled={decideMutation.isPending}
                                onClick={() => { setNote(""); setAction({ request, decision: "approve" }); }}
                              >
                                {request.review_stage === "supervisor" ? "Teruskan ke HRD" : "Setujui Cuti"}
                              </Button>
                              <Button
                                size="sm"
                                variant="outline"
                                disabled={decideMutation.isPending}
                                onClick={() => { setNote(""); setAction({ request, decision: "reject" }); }}
                              >
                                Tolak
                              </Button>
                            </div>
                          ) : (
                            <span className="text-slate-400">—</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
      <Dialog open={action != null} onOpenChange={(open) => { if (!open && !decideMutation.isPending) setAction(null); }}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{action?.decision === "reject" ? "Tolak pengajuan" :
              action?.request.review_stage === "supervisor" ? "Teruskan ke HRD" : "Setujui cuti"}</DialogTitle>
            <DialogDescription>{action?.request.employee_name ?? "Karyawan"} · {action?.request.days} hari</DialogDescription>
          </DialogHeader>
          <Textarea aria-label="Catatan keputusan" placeholder="Catatan (opsional)" value={note} maxLength={500} onChange={(event) => setNote(event.target.value)} />
          <DialogFooter>
            <Button variant="outline" disabled={decideMutation.isPending} onClick={() => setAction(null)}>Batal</Button>
            <Button disabled={!action || decideMutation.isPending} onClick={() => {
              if (action) decideMutation.mutate({ id: action.request.id, decision: action.decision, note });
            }}>Konfirmasi</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
