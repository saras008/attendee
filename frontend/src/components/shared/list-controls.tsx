"use client";
import { useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";

const sizes = [10, 25, 50, 100];
export function useListPage(initialSize: number) {
  const query =
    typeof window === "undefined"
      ? null
      : new URLSearchParams(window.location.search);
  const raw = query?.get("page") ?? "";
  const requested = Number(query?.get("page_size"));
  const [page, setPage] = useState(
    /^[1-9]\d{0,4}$/.test(raw) ? Number(raw) : 1,
  );
  const [size, setSize] = useState(
    sizes.includes(requested) ? requested : initialSize,
  );
  return { page, setPage, size, setSize };
}

export function ListControls({
  size,
  sort,
  onSize,
  onSort,
  reset,
  choices,
  children,
}: {
  size: number;
  sort: string;
  onSize: (n: number) => void;
  onSort: (v: string) => void;
  reset: () => void;
  choices: Record<string, string>;
  children?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-center gap-3 text-sm">
      <label>
        Urutkan{" "}
        <select
          className="rounded border border-line p-1"
          value={sort}
          onChange={(e) => onSort(e.target.value)}
        >
          {Object.entries(choices).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <label>
        Baris{" "}
        <select
          className="rounded border border-line p-1"
          value={size}
          onChange={(e) => onSize(Number(e.target.value))}
        >
          {sizes.map((n) => (
            <option key={n}>{n}</option>
          ))}
        </select>
      </label>
      {children}
      <Button variant="outline" size="sm" onClick={reset}>
        Atur ulang
      </Button>
    </div>
  );
}
