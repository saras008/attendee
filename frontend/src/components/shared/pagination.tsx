"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";

import { Button } from "@/components/ui/button";
import type { Paginated } from "@/lib/api/types";

export function Pagination({
  result,
  page,
  onPageChange,
}: {
  result?: Paginated<unknown> | null;
  page: number;
  onPageChange: (page: number) => void;
}) {
  if (!result || result.pages <= 1) return null;
  return (
    <div className="flex flex-col items-center justify-between gap-3 border-t px-4 py-3 sm:flex-row">
      <p className="text-xs text-muted-foreground">
        Halaman {page} dari {result.pages} · {result.total} data
      </p>
      <div className="flex items-center gap-2">
        <Button
          variant="outline"
          size="sm"
          disabled={page <= 1}
          onClick={() => onPageChange(page - 1)}
        >
          <ChevronLeft /> Sebelumnya
        </Button>
        <Button
          variant="outline"
          size="sm"
          disabled={page >= result.pages}
          onClick={() => onPageChange(page + 1)}
        >
          Berikutnya <ChevronRight />
        </Button>
      </div>
    </div>
  );
}
