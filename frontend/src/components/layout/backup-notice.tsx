"use client";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { api } from "@/lib/api/client";

export function BackupNotice({ user }: { user: string }) {
  const [hidden, setHidden] = useState("");
  const path = usePathname();
  const { data } = useQuery({
    queryKey: ["backup-notice", user],
    queryFn: () => api.get<{ id: string; state: string }[]>("reports/backups"),
    refetchInterval: 30000,
    retry: false,
  });
  const item = data?.find((j) =>
    ["ready", "partial", "confirm", "failed"].includes(j.state),
  );
  if (!item || hidden === item.id + item.state || path === "/photo-backups")
    return null;
  return (
    <div
      role="status"
      className="mb-3 flex justify-between gap-3 rounded-lg border bg-background p-3 text-sm"
    >
      <Link className="underline" href="/photo-backups?tab=history">
        Backup Foto ·{" "}
        {item.state === "confirm"
          ? "Perlu konfirmasi"
          : item.state === "failed"
            ? "Gagal diproses"
            : "Siap diunduh"}
      </Link>
      <button onClick={() => setHidden(item.id + item.state)}>Tutup</button>
    </div>
  );
}
