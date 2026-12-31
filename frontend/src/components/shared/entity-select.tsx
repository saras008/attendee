"use client";

import { useQuery } from "@tanstack/react-query";
import { Check, ChevronsUpDown, LoaderCircle, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api/client";
import { cn } from "@/lib/utils";

export interface EntityOption {
  value: string;
  label: string;
  description?: string;
  keywords?: string;
}

interface EntitySelectProps {
  value: string;
  valueLabel?: string | null;
  onChange: (value: string) => void;
  options?: EntityOption[];
  endpoint?: string;
  params?: Record<string, unknown>;
  mapItem?: (item: any) => EntityOption;
  placeholder?: string;
  searchPlaceholder?: string;
  ariaLabel: string;
  disabled?: boolean;
  allowClear?: boolean;
  emptyMessage?: string;
  className?: string;
}

function useDebounced(value: string, delay = 250) {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(id);
  }, [value, delay]);
  return debounced;
}

export function EntitySelect({
  value,
  valueLabel,
  onChange,
  options: staticOptions,
  endpoint,
  params,
  mapItem,
  placeholder = "Select…",
  searchPlaceholder = "Search…",
  ariaLabel,
  disabled,
  allowClear = true,
  emptyMessage = "No matches found.",
  className,
}: EntitySelectProps) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const debouncedSearch = useDebounced(search);
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function onDocClick(event: MouseEvent) {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  const query = useQuery({
    queryKey: ["entity-select", endpoint, params, debouncedSearch],
    queryFn: async () => {
      if (!endpoint || !mapItem) return [] as EntityOption[];
      const data = await api.get<any>(endpoint, {
        params: { ...params, page: 1, page_size: 20, search: debouncedSearch || undefined },
      });
      const items = Array.isArray(data) ? data : data?.items ?? [];
      return items.map(mapItem);
    },
    enabled: open && Boolean(endpoint && mapItem),
    staleTime: 30_000,
    retry: false,
  });

  const options = useMemo(() => {
    const base: EntityOption[] = staticOptions ?? query.data ?? [];
    if (!search || endpoint) return base;
    const q = search.toLowerCase();
    return base.filter(
      (o: EntityOption) =>
        o.label.toLowerCase().includes(q) ||
        o.description?.toLowerCase().includes(q) ||
        o.keywords?.toLowerCase().includes(q) ||
        o.value.toLowerCase().includes(q),
    );
  }, [staticOptions, query.data, search, endpoint]);

  const selected = useMemo(() => {
    const all: EntityOption[] = [...(staticOptions ?? []), ...(query.data ?? [])];
    return all.find((o: EntityOption) => o.value === value);
  }, [staticOptions, query.data, value]);

  return (
    <div ref={rootRef} className={cn("relative", className)}>
      <div className="flex gap-1">
        <Button
          type="button"
          variant="outline"
          role="combobox"
          aria-label={ariaLabel}
          aria-expanded={open}
          disabled={disabled}
          className="w-full justify-between font-normal"
          onClick={() => setOpen((v) => !v)}
        >
          <span className={cn("truncate", !selected && !(value && valueLabel) && "text-muted-foreground")}>
            {selected?.label ?? (value ? valueLabel : undefined) ?? placeholder}
          </span>
          <ChevronsUpDown className="size-4 shrink-0 opacity-50" />
        </Button>
        {allowClear && value ? (
          <Button
            type="button"
            variant="ghost"
            size="icon"
            data-tooltip="Hapus pilihan" aria-label={`Clear ${ariaLabel}`}
            onClick={() => {
              onChange("");
              setSearch("");
            }}
          >
            <X className="size-4" />
          </Button>
        ) : null}
      </div>
      {open ? (
        <div className="absolute z-50 mt-1 w-full rounded-md border bg-popover p-2 shadow-md">
          <Input
            autoFocus
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={searchPlaceholder}
            aria-label={`Search ${ariaLabel}`}
            className="mb-2 h-8"
          />
          <div className="max-h-60 overflow-auto">
            {query.isPending && endpoint ? (
              <div className="flex items-center gap-2 px-2 py-3 text-sm text-muted-foreground">
                <LoaderCircle className="size-4 animate-spin" /> Loading…
              </div>
            ) : query.isError && endpoint ? (
              <div role="alert" className="space-y-2 p-2 text-sm">
                <p>Daftar gagal dimuat.</p>
                <Button type="button" variant="outline" disabled={query.isFetching} onClick={() => void query.refetch()}>Coba lagi</Button>
              </div>
            ) : options.length ? (
              options.map((option) => {
                const active = option.value === value;
                return (
                  <button
                    key={option.value}
                    type="button"
                    className={cn(
                      "flex w-full items-start gap-2 rounded-sm px-2 py-2 text-left text-sm hover:bg-accent",
                      active && "bg-accent",
                    )}
                    onClick={() => {
                      onChange(option.value);
                      setOpen(false);
                      setSearch("");
                    }}
                  >
                    <Check className={cn("mt-0.5 size-4 shrink-0", active ? "opacity-100" : "opacity-0")} />
                    <div className="min-w-0">
                      <div className="truncate font-medium">{option.label}</div>
                      {option.description ? (
                        <div className="truncate text-xs text-muted-foreground">{option.description}</div>
                      ) : null}
                    </div>
                  </button>
                );
              })
            ) : (
              <p className="px-2 py-3 text-sm text-muted-foreground">{emptyMessage}</p>
            )}
          </div>
        </div>
      ) : null}
    </div>
  );
}
