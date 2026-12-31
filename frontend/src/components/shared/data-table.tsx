"use client";

import {
  createColumnHelper,
  metaHelper,
  tableFeatures,
  useTable,
} from "@tanstack/react-table";
import type { ReactNode } from "react";
import { useMemo } from "react";

import { EmptyState, LoadingBlock } from "@/components/ui/feedback";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";

interface ColumnMeta {
  className?: string;
  headClassName?: string;
}

const features = tableFeatures({
  columnMeta: metaHelper<ColumnMeta>(),
});

export interface DataTableColumn<T> {
  key: string;
  header: string;
  cell?: (row: T) => ReactNode;
  className?: string;
  headClassName?: string;
}

interface DataTableProps<T> {
  data: T[];
  columns: DataTableColumn<T>[];
  isLoading?: boolean;
  stickyHeader?: boolean;
  emptyTitle?: string;
  emptyDescription?: string;
  getRowId?: (row: T) => string;
  onRowClick?: (row: T) => void;
}

export function DataTable<T extends { id?: string }>({
  data,
  columns,
  isLoading = false,
  stickyHeader = true,
  emptyTitle = "Belum ada data",
  emptyDescription = "Periksa filter atau tambahkan data pertama.",
  getRowId,
  onRowClick,
}: DataTableProps<T>) {
  const helper = useMemo(() => createColumnHelper<typeof features, T>(), []);
  const tableColumns = useMemo(
    () =>
      helper.columns(
        columns.map((column) =>
          helper.accessor(
            (row: T) => (row as Record<string, unknown>)[column.key],
            {
              id: column.key,
              header: column.header,
              meta: {
                className: column.className,
                headClassName: column.headClassName,
              },
              cell: (info) =>
                column.cell ? column.cell(info.row.original) : ((info.getValue() ?? "—") as ReactNode),
            },
          ),
        ) as never,
      ),
    [columns, helper],
  );

  const table = useTable({
    features,
    columns: tableColumns,
    data,
    ...(getRowId ? { getRowId: (row: T) => getRowId(row) } : {}),
  });

  if (isLoading) return <LoadingBlock />;
  if (data.length === 0) return <EmptyState title={emptyTitle} description={emptyDescription} />;

  return (
    <Table containerClassName={stickyHeader ? "max-h-[min(65vh,44rem)] overflow-auto" : undefined}>
      <TableHeader className={stickyHeader ? "sticky top-0 z-10 bg-slate-50 shadow-[0_1px_0_var(--border)]" : undefined}>
        {table.getHeaderGroups().map((headerGroup) => (
          <TableRow key={headerGroup.id}>
            {headerGroup.headers.map((header) => (
              <TableHead scope="col" key={header.id} className={header.column.columnDef.meta?.headClassName}>
                {header.isPlaceholder ? null : <table.FlexRender header={header} />}
              </TableHead>
            ))}
          </TableRow>
        ))}
      </TableHeader>
      <TableBody>
        {table.getRowModel().rows.map((row) => (
          <TableRow
            key={row.id}
            tabIndex={onRowClick ? 0 : undefined}
            onKeyDown={onRowClick ? (event) => {
              if (event.target === event.currentTarget && ["Enter", " "].includes(event.key)) {
                event.preventDefault();
                onRowClick(row.original);
              }
            } : undefined}
            onClick={onRowClick ? () => onRowClick(row.original) : undefined}
            className={cn(onRowClick && "cursor-pointer")}
          >
            {row.getAllCells().map((cell) => (
              <TableCell key={cell.id} className={cell.column.columnDef.meta?.className}>
                <table.FlexRender cell={cell} />
              </TableCell>
            ))}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
