import { useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api/client";

export const reviewRoot = "attendance/records";
export const correctionsPath = "attendance/time-corrections";
export const pendingPath = "attendance/approvals/pending";

type Action = { path: string; payload: Record<string, unknown>; success: string };

export function useReviewAction() {
  const client = useQueryClient();
  const [notice, setNotice] = useState("");
  const inFlight = useRef(false);
  const mutation = useMutation({
    mutationFn: ({ path, payload }: Action) => api.post(path, payload),
    retry: false,
    onMutate: () => setNotice(""),
    onSuccess: (_, action) => setNotice(action.success),
    onError: error => {
      const status = error && typeof error === "object" && "status" in error ? error.status : undefined;
      setNotice(status === 409 ? "Data berubah atau periode terkunci. Periksa versi terbaru sebelum melanjutkan."
        : status === 403 || status === 404 ? "Tindakan tidak tersedia untuk akun atau penugasan ini."
        : status === 422 ? "Periksa waktu, alasan dan bukti pengajuan."
        : "Hasil belum terkonfirmasi. Periksa antrean sebelum mencoba kembali.");
    },
    onSettled: async () => {
      await Promise.all([
        "review-queue", "attendance-records", "attendance-matrix", "dashboard-summary",
        "attendance-patterns", "attendance-timeline", "attendance-location-audit", "attendance-sync", "photo-reviews",
      ].map(key => client.invalidateQueries({ queryKey: [key] })));
    },
  });
  function submit(action: Action, callbacks?: { onSettled: () => void }) {
    if (inFlight.current) return;
    inFlight.current = true;
    void mutation.mutateAsync(action).then(release, release);
    function release() {
      inFlight.current = false;
      callbacks?.onSettled();
    }
  }
  return {
    notice, mutation: { isError: mutation.isError, isPending: mutation.isPending, mutate: submit },
    clear: () => setNotice(""),
  };
}

export type ReviewAction = ReturnType<typeof useReviewAction>["mutation"];
const choices = {
  approve: "Setujui",
  reject: "Tolak",
  clarify: "Minta kelengkapan",
};

export function DecisionForm({ id, version, correction, action }: {
  id: string;
  version: string;
  correction?: boolean;
  action: ReviewAction;
}) {
  const [comments, setComments] = useState("");
  const [choice, setChoice] = useState<keyof typeof choices>();
  const [invalid, setInvalid] = useState("");

  function confirm() {
    if (!choice || action.isPending) return;
    const clarification = choice === "clarify" && !correction;
    action.mutate({
      path: correction ? `${correctionsPath}/${id}/review` :
        `${reviewRoot}/${id}/${clarification ? "clarification" : "review"}`,
      payload: {
        ...(!clarification && { decision: choice }),
        comments: comments.trim() || null,
        review_version: version,
      },
      success: choice === "clarify" ? "Kelengkapan diminta. Pengajuan tetap menunggu tinjauan." : "Keputusan tersimpan.",
    }, { onSettled: () => setChoice(undefined) });
  }

  return (
    <fieldset className="space-y-2" disabled={action.isPending}>
      <label className="block font-medium">Catatan peninjau
        <textarea className="mt-1 block w-full rounded border p-2 font-normal" readOnly={!!choice}
          maxLength={1000} value={comments} onChange={event => { setInvalid(""); setComments(event.target.value); }} />
      </label>
      {invalid && <p role="alert">{invalid}</p>}
      {choice ? <div className="flex flex-wrap items-center gap-2">
        <span>{choices[choice]} untuk pengajuan ini?</span>
        <Button onClick={confirm}>Konfirmasi keputusan</Button>
        <Button variant="outline" onClick={() => setChoice(undefined)}>Batal</Button>
      </div> : <div className="flex flex-wrap gap-2">
        {(Object.keys(choices) as (keyof typeof choices)[]).map(value =>
          <Button key={value} variant={value === "approve" ? "default" : "outline"} onClick={() => {
            if (value === "reject" && !comments.trim()) return setInvalid("Alasan penolakan wajib diisi.");
            if (value === "clarify" && (comments.trim().length < 5 || comments.trim().length > 500)) {
              return setInvalid("Permintaan kelengkapan minimal 5 karakter dan maksimal 500 karakter.");
            }
            setInvalid("");
            setChoice(value);
          }}>{choices[value]}</Button>)}
      </div>}
    </fieldset>
  );
}
