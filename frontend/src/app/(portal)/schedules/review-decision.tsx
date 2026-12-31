import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

export function ReviewDecision({ approveLabel, reviewOnly, busy, maxLength, submit }: {
  approveLabel: string;
  reviewOnly?: boolean;
  busy: boolean;
  maxLength: number;
  submit: (approve: boolean, note: string) => void;
}) {
  const [approve, setApprove] = useState<boolean>();
  const [note, setNote] = useState("");
  return <fieldset disabled={busy} className="space-y-2">
    {approve === undefined ? <div className="flex flex-wrap gap-2">
      <Button size="sm" onClick={() => setApprove(true)}>{approveLabel}</Button>
      {!reviewOnly && <Button size="sm" variant="outline" onClick={() => setApprove(false)}>Tolak</Button>}
    </div> : <>
      <label className="block">Alasan keputusan
        <Textarea value={note} maxLength={maxLength} required placeholder={`3–${maxLength} karakter`}
          onChange={event => setNote(event.target.value)} />
      </label>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" disabled={busy || note.trim().length < 3} onClick={() => submit(approve, note.trim())}>
          Konfirmasi · {approve ? approveLabel : "Tolak"}
        </Button>
        <Button size="sm" variant="outline" onClick={() => { setNote(""); setApprove(undefined); }}>Batal</Button>
      </div>
    </>}
  </fieldset>;
}
