import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, apiDownload } from "@/lib/api/client";
import { Alert } from "@/components/ui/feedback";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/toast";
import { root, type Version, type Impact } from "./policy";
import { Review } from "./review";

export function Files({ row, previous }: { row?: Version; previous?: Version }) {
  const download = useMutation({
    mutationFn: (kind: string) =>
      apiDownload(
        root + "/export",
        { kind, version_id: row?.id, previous_id: previous?.id },
        "kebijakan-" + kind + "." + (kind === "pdf" ? "pdf" : kind === "audit" ? "csv" : "xlsx"),
      ),
  });
  const options = row
    ? [
        ...(row.approval_status === "approved" ? [["pdf", "Dokumen PDF"]] : []),
        ...(previous ? [["comparison", "Perbandingan Excel"]] : []),
      ]
    : [
        ["list", "Daftar Excel"],
        ["audit", "Audit CSV"],
      ];
  return (
    <div className="flex flex-wrap gap-2">
      {options.map(([kind, label]) => (
        <Button
          key={kind}
          size="sm"
          variant="outline"
          disabled={download.isPending}
          onClick={() => download.mutate(kind)}
        >
          {label}
        </Button>
      ))}
      {download.isError && <Alert variant="destructive">{download.error.message}</Alert>}
    </div>
  );
}

export function Inbox({ viewer }: { viewer: string }) {
  const query = useQuery({
    queryKey: ["attendance-policies", "notices", viewer],
    queryFn: () => api.get<{ message: string; id: string; created_at: string }[]>(root + "/notices"),
    enabled: !!viewer,
    refetchInterval: 60000,
  });
  if (query.isError) return <Alert variant="destructive">{query.error.message}</Alert>;
  if (!query.data?.length) return null;
  return (
    <details className="rounded-lg border p-3 text-sm">
      <summary className="cursor-pointer font-medium">Pemberitahuan kebijakan ({query.data.length})</summary>
      {query.data.map((n) => (
        <p key={n.id} className="mt-2">
          {new Date(n.created_at).toLocaleDateString("id-ID")} · {n.message}
        </p>
      ))}
    </details>
  );
}

export function Decision({ row, viewer, close }: { row: Version; viewer: string; close: () => void }) {
  const [reason, setReason] = useState("");
  const [replace, setReplace] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const { toast } = useToast();
  const client = useQueryClient();
  const base = root + "/versions/" + row.id;
  const pending = row.approval_status === "pending";
  const owner = row.workflow?.submitted_by === viewer;
  const archive = ["ended", "inactive"].includes(row.state);
  const draft =
    row.state === "draft" && !row.historical && (pending || row.approval_status === "not_submitted");
  const query = useQuery({
    queryKey: ["attendance-policies", "review", viewer, row.id],
    queryFn: () => api.get<Impact & { review_id: string }>(base + "/review"),
    enabled: draft,
    retry: false,
    refetchOnWindowFocus: false,
    gcTime: 0,
  });
  const result = query.data;
  const decision = useMutation({
    mutationFn: (action: string) =>
      api.post(base + "/decision", { action, reason, replace, review_id: result?.review_id }),
    onSuccess: async (_, action) => {
      close();
      toast({
        title: (
          {
            submit: "Pengajuan dikirim",
            approve: "Pengajuan disetujui",
            publish: "Kebijakan diterbitkan",
            reject: "Pengajuan ditolak",
            cancel: "Pengajuan dibatalkan",
            archive: "Versi diarsipkan",
          } as Record<string, string>
        )[action],
        variant: "success",
      });
      await client.invalidateQueries({ queryKey: ["attendance-policies"] });
    },
  });
  if (!draft && !archive)
    return row.workflow?.note ? <p className="text-sm">Catatan keputusan · {row.workflow.note}</p> : null;
  const busy = decision.isPending;
  return (
    <section className="space-y-4 border-t pt-4 text-sm">
      <h3 className="font-semibold">{archive ? "Arsipkan versi" : "Tinjauan penerbitan"}</h3>
      {query.isError && <Alert variant="destructive">{query.error.message}</Alert>}
      {draft && query.isPending && <p>Menghitung dampak…</p>}
      {draft && result && (
        <>
          <Review review={result} />
          {(!pending || !owner) && (
            <>
              {result.conflicts.length > 0 && (
                <label className="flex gap-2">
                  <input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} />
                  Akhiri versi sebelumnya sehari sebelum versi ini berlaku.
                </label>
              )}
              <label className="flex gap-2">
                <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
                Saya sudah meninjau perubahan aturan dan dampaknya.
              </label>
              <Button
                disabled={
                  busy || !confirmed || result.missing_base || (!!result.conflicts.length && !replace)
                }
                onClick={() =>
                  decision.mutate(pending ? "approve" : result.risks.length ? "submit" : "publish")
                }
              >
                {pending
                  ? "Setujui dan terbitkan"
                  : result.risks.length
                    ? "Ajukan persetujuan"
                    : "Terbitkan kebijakan"}
              </Button>
            </>
          )}
        </>
      )}
      {(pending || archive) && (
        <div className="space-y-2">
          <label className="block">
            Alasan {archive ? "pengarsipan" : owner ? "pembatalan" : "penolakan"}
            <textarea
              className="mt-1 block w-full rounded-md border p-2"
              maxLength={500}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          </label>
          <Button
            variant="outline"
            disabled={busy || !reason.trim()}
            onClick={() => decision.mutate(archive ? "archive" : owner ? "cancel" : "reject")}
          >
            {archive ? "Arsipkan" : owner ? "Batalkan pengajuan" : "Tolak pengajuan"}
          </Button>
        </div>
      )}
      {decision.isError && <Alert variant="destructive">{decision.error.message}</Alert>}
    </section>
  );
}
