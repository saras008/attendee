"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BellPlus, History, MapPin, Megaphone, Send, Users } from "lucide-react";
import { useState, type FormEvent } from "react";

import { PageHeader } from "@/components/shared/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Alert, EmptyState, LoadingBlock } from "@/components/ui/feedback";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { useToast } from "@/components/ui/toast";
import { api, ApiError } from "@/lib/api/client";
import { fetchOffsetList } from "@/lib/api/offset-list";
import { endpoints } from "@/lib/api/endpoints";
import type { Office, Paginated } from "@/lib/api/types";
import { cn, formatNumber } from "@/lib/utils";
import { DEFAULT_TIMEZONE, timestampIn, zoneLabel } from "@/lib/timezone";

const announcementTime = timestampIn(DEFAULT_TIMEZONE);
const displayTime = (value: string) => `${announcementTime.format(new Date(value))} ${zoneLabel(DEFAULT_TIMEZONE)}`;
const fieldStyle = "border-slate-200 bg-slate-50 shadow-none";

type Announcement = {
  id: string;
  office_id: string | null;
  title: string;
  body: string;
  requires_acknowledgement: boolean;
  expires_at: string | null;
  created_at: string;
  recipient_count: number;
  read_count: number;
  acknowledged_count: number;
};

type AnnouncementDraft = {
  title: string;
  body: string;
  officeId: string;
  requiresAcknowledgement: boolean;
  expiresAt: string;
  notifyScope: "" | "none" | "site" | "organization";
};

const EMPTY_DRAFT: AnnouncementDraft = {
  title: "",
  body: "",
  officeId: "",
  requiresAcknowledgement: false,
  expiresAt: "",
  notifyScope: "",
};

function toPayload(draft: AnnouncementDraft) {
  return {
    title: draft.title.trim(),
    body: draft.body.trim(),
    office_id: draft.officeId || null,
    requires_acknowledgement: draft.requiresAcknowledgement,
    expires_at: draft.expiresAt ? new Date(draft.expiresAt).toISOString() : null,
    ...(draft.notifyScope ? { notify_scope: draft.notifyScope } : {}),
  };
}

export default function AnnouncementsPage() {
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const [draft, setDraft] = useState<AnnouncementDraft>(EMPTY_DRAFT);
  const [formError, setFormError] = useState<string | null>(null);

  const announcementsQuery = useQuery({
    queryKey: ["announcements"],
    queryFn: () => fetchOffsetList<Announcement>(endpoints.announcements.list),
  });

  const officesQuery = useQuery({
    queryKey: ["offices", "announcement-options"],
    queryFn: async () => {
      const items = new Map<string, Office>();
      for (let page = 1; ; page++) {
        const result = await api.get<Paginated<Office>>(endpoints.offices.list, {
          params: { page, page_size: 100 },
        });
        for (const office of result.items) items.set(office.id, office);
        if (page >= result.pages || items.size >= result.total || !result.items.length) {
          return { items: [...items.values()], total: result.total };
        }
      }
    },
  });

  const createMutation = useMutation({
    mutationFn: (payload: ReturnType<typeof toPayload>) =>
      api.post<Announcement>(endpoints.announcements.create, payload),
    onSuccess: async () => {
      setDraft(EMPTY_DRAFT);
      setFormError(null);
      toast({ title: "Pengumuman terkirim", variant: "success" });
      await queryClient.invalidateQueries({ queryKey: ["announcements"] });
    },
    onError: (error) => {
      const message = error instanceof ApiError ? error.message : "Pengumuman tidak dapat dikirim";
      setFormError(message);
    },
  });

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!draft.title.trim() || !draft.body.trim()) {
      setFormError("Judul dan isi pengumuman wajib diisi");
      return;
    }
    if (draft.expiresAt && new Date(draft.expiresAt).getTime() <= Date.now()) {
      setFormError("Batas tayang harus di masa depan");
      return;
    }
    createMutation.mutate(toPayload(draft));
  }

  const offices = officesQuery.data?.items ?? [];
  const officeNames = new Map(offices.map((office) => [office.id, office.name]));
  const announcements = announcementsQuery.data ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Pengumuman"
        description="Kirim informasi ke kotak masuk aplikasi karyawan dan pantau siapa yang sudah membaca."
        actions={officesQuery.data && <Badge className="gap-1.5">
          <Megaphone className="size-3.5" aria-hidden="true" /> {formatNumber(officesQuery.data.total)} lokasi dalam cakupan
        </Badge>}
      />

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
        <Card className="min-w-0 border-slate-200 bg-white">
          <CardHeader className="mx-5 mb-5 flex-row items-center gap-3 border-b border-slate-200 px-0">
            <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-indigo-100 text-indigo-800">
              <BellPlus className="size-5" aria-hidden="true" />
            </span>
            <div className="space-y-1.5">
              <CardTitle>Buat pengumuman</CardTitle>
              <CardDescription>Pilih penerima dan atur cara pesan dikirim.</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            <form className="space-y-4" onSubmit={handleSubmit} aria-label="Form pengumuman">
              <div className="space-y-1.5">
                <label htmlFor="announcement-title" className="text-sm font-medium">Judul</label>
                <Input
                  id="announcement-title"
                  className={fieldStyle}
                  placeholder="Contoh: Jadwal briefing pagi"
                  maxLength={150}
                  value={draft.title}
                  onChange={(event) => setDraft({ ...draft, title: event.target.value })}
                />
              </div>
              <div className="space-y-1.5">
                <label htmlFor="announcement-body" className="text-sm font-medium">Isi pengumuman</label>
                <Textarea
                  id="announcement-body"
                  className={fieldStyle}
                  placeholder="Tulis informasi yang perlu diketahui karyawan…"
                  rows={5}
                  maxLength={4000}
                  value={draft.body}
                  onChange={(event) => setDraft({ ...draft, body: event.target.value })}
                />
              </div>
              <div className="space-y-1.5">
                <label htmlFor="announcement-office" className="text-sm font-medium">Tujuan</label>
                <Select
                  id="announcement-office"
                  className={fieldStyle}
                  value={draft.officeId}
                  onChange={(event) => {
                    const officeId = event.target.value;
                    setDraft((current) => ({
                      ...current, officeId,
                      notifyScope: current.notifyScope === (officeId ? "organization" : "site") ? "" : current.notifyScope,
                    }));
                  }}
                >
                  <option value="">Seluruh karyawan</option>
                  {offices.map((office) => (
                    <option key={office.id} value={office.id}>{office.name}</option>
                  ))}
                </Select>
                {officesQuery.isError && <p className="text-xs text-destructive">
                  Daftar lokasi gagal dimuat. <button type="button" className="underline" onClick={() => void officesQuery.refetch()}>Coba lagi</button>
                </p>}
              </div>
              <div className="space-y-1.5">
                <label htmlFor="announcement-notify-scope" className="text-sm font-medium">Notifikasi lonceng</label>
                <Select
                  id="announcement-notify-scope"
                  className={fieldStyle}
                  aria-describedby="announcement-notify-help"
                  value={draft.notifyScope}
                  onChange={(event) => setDraft({
                    ...draft,
                    notifyScope: event.target.value as AnnouncementDraft["notifyScope"],
                  })}
                >
                  <option value="">Ikuti tujuan pengumuman</option>
                  {draft.officeId
                    ? <option value="site">Lokasi terpilih</option>
                    : <option value="organization">Seluruh organisasi</option>}
                  <option value="none">Tanpa notifikasi</option>
                </Select>
                <p id="announcement-notify-help" className="text-xs text-muted-foreground">
                  {draft.notifyScope === "none" ? "Pesan tetap masuk ke kotak masuk karyawan." : draft.officeId
                    ? "Lonceng akan muncul untuk penerima di lokasi terpilih."
                    : "Lonceng akan muncul untuk seluruh penerima di organisasi."}
                </p>
              </div>
              <div className="space-y-1.5">
                <label htmlFor="announcement-expires" className="text-sm font-medium">Batas tayang (opsional)</label>
                <Input
                  id="announcement-expires"
                  className={fieldStyle}
                  type="datetime-local"
                  value={draft.expiresAt}
                  onChange={(event) => setDraft({ ...draft, expiresAt: event.target.value })}
                />
              </div>
              <div className="flex items-center justify-between gap-4 rounded-lg border border-slate-200 bg-slate-50 p-4">
                <div>
                  <p className="text-sm font-medium">Wajib konfirmasi</p>
                  <p className="text-xs text-muted-foreground">Karyawan harus menekan &quot;Saya sudah membaca&quot;.</p>
                </div>
                <Switch
                  aria-label="Wajib konfirmasi"
                  checked={draft.requiresAcknowledgement}
                  onCheckedChange={(checked) => setDraft({ ...draft, requiresAcknowledgement: checked })}
                />
              </div>
              {formError ? <Alert variant="destructive">{formError}</Alert> : null}
              <Button type="submit" className="bg-blue-700 hover:bg-blue-800" disabled={createMutation.isPending}>
                <Send className="size-4" aria-hidden="true" />
                {createMutation.isPending ? "Mengirim…" : "Kirim pengumuman"}
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card className="min-w-0 border-slate-200 bg-white">
          <CardHeader className="mx-5 mb-5 flex-row flex-wrap items-center gap-3 border-b border-slate-200 px-0">
            <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-emerald-100 text-emerald-800">
              <History className="size-5" aria-hidden="true" />
            </span>
            <div className="min-w-0 flex-1 space-y-1.5">
              <CardTitle>Riwayat pengumuman</CardTitle>
              <CardDescription>Pantau pembacaan dan konfirmasi karyawan.</CardDescription>
            </div>
            {announcementsQuery.isSuccess && <Badge>{formatNumber(announcements.length)} pengumuman</Badge>}
          </CardHeader>
          <CardContent className="space-y-3">
            {announcementsQuery.isLoading ? <LoadingBlock label="Memuat pengumuman…" /> : null}
            {announcementsQuery.isError ? (
              <Alert variant="destructive">
                Pengumuman tidak dapat dimuat.{" "}
                <button type="button" className="underline" onClick={() => void announcementsQuery.refetch()}>Coba lagi</button>
              </Alert>
            ) : null}
            {!announcementsQuery.isLoading && !announcementsQuery.isError && announcements.length === 0 ? (
              <EmptyState title="Belum ada pengumuman" description="Pengumuman yang dikirim akan tampil di sini." />
            ) : null}
            {announcements.map((item) => (
              <article key={item.id} className="rounded-xl border border-slate-200 bg-white p-4 sm:p-5">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <h3 className="min-w-0 break-words font-semibold text-slate-900">{item.title}</h3>
                  <time dateTime={item.created_at} className="text-xs tabular-nums text-slate-500">{displayTime(item.created_at)}</time>
                </div>
                <p className="mt-2 whitespace-pre-wrap break-words text-sm leading-relaxed text-slate-700">{item.body}</p>
                <div className="mt-4 flex flex-wrap items-center gap-2 text-xs text-slate-600">
                  <Badge className={cn("gap-1", item.office_id && "bg-teal-100 text-teal-900")}>
                    {item.office_id ? <MapPin className="size-3.5" aria-hidden="true" /> : <Users className="size-3.5" aria-hidden="true" />}
                    {item.office_id ? officeNames.get(item.office_id) ?? "Lokasi tertentu" : "Seluruh karyawan"}
                  </Badge>
                  {item.expires_at && <span>Tayang sampai <time dateTime={item.expires_at}>{displayTime(item.expires_at)}</time></span>}
                </div>
                <dl className="mt-4 grid grid-cols-3 gap-2 text-center">
                  <HistoryMetric label="Penerima" value={formatNumber(item.recipient_count)} tone="bg-indigo-100 text-indigo-950" />
                  <HistoryMetric label="Sudah dibaca" value={formatNumber(item.read_count)} tone="bg-emerald-100 text-emerald-950" />
                  <HistoryMetric label="Dikonfirmasi"
                    value={item.requires_acknowledgement ? formatNumber(item.acknowledged_count) : "—"}
                    tone={item.requires_acknowledgement ? "bg-amber-100 text-amber-950" : "bg-slate-100 text-slate-600"}
                    note={item.requires_acknowledgement ? undefined : "Konfirmasi tidak diwajibkan"} />
                </dl>
              </article>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}


function HistoryMetric({ label, value, tone, note }: { label: string; value: string; tone: string; note?: string }) {
  return (
    <div className={cn("rounded-lg px-1.5 py-2.5", tone)}>
      <dt className="text-xs font-medium">{label}</dt>
      <dd className="mt-0.5 text-lg font-semibold tabular-nums">{value}{note && <span className="sr-only">{note}</span>}</dd>
    </div>
  );
}
