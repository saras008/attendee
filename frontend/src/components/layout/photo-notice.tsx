"use client";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api/client";

type Notice = {
  id: string; office: string; organization: string; site: string;
  state: "confirm" | "ready"; expires: string | null;
};

export function PhotoNotice({ user }: { user: string }) {
  const [dismissed, dismiss] = useState("");
  const { data } = useQuery({
    queryKey: ["photo-notice", user],
    queryFn: () => api.get<Notice | null>("reports/photos/notice"),
    refetchInterval: 30000,
    retry: false,
  });
  if (!data || dismissed === data.id + data.state) return null;
  return (
    <div role="status" className="mb-3 flex items-center justify-between gap-3 rounded-md border bg-background p-3 text-sm">
      <Link className="underline" href={`/reports?mode=rekap&organization_id=${data.organization}&office_id=${data.office}`}>
        Rekap berfoto · {data.site} · {data.expires ? "Siap diunduh hingga " + new Date(data.expires).toLocaleString("id-ID") : "Perlu konfirmasi"}
      </Link>
      <button onClick={() => dismiss(data.id + data.state)}>Tutup</button>
    </div>
  );
}
