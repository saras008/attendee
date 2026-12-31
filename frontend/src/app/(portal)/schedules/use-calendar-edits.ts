import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

import { api, ApiError } from "@/lib/api/client";
import { endpoints } from "@/lib/api/endpoints";
import type { ShiftMatrixResponse } from "@/lib/api/types";
import { useToast } from "@/components/ui/toast";
import { monday } from "./calendar-period";
import type { CellValue } from "./shift-cell";

export type Cell = { employee_id: string; work_date: string; shift_ids: string[] | null };
type Week = { week_start: string; updated_at: string | null };
type Batch = { weeks: Week[]; changed: number; before: Cell[] };
type Change = { before: Cell[]; after: Cell[] };
type History = { version: string; undo: Change[]; redo: Change[] };
type Edit = { cells: Cell[]; direction?: "undo" | "redo"; single?: { before: Cell; value: CellValue } };

export const cellKey = (cell: Cell) => cell.employee_id + "/" + cell.work_date;
const signature = (weeks: Week[]) => JSON.stringify(weeks.map(w => [w.week_start, w.updated_at]));

export function useCalendarEdits(calendars: ShiftMatrixResponse[], invalidate: () => Promise<unknown>, close: () => void) {
  const { toast } = useToast();
  const [history, setHistory] = useState<History>();
  const version = signature(calendars);
  const valid = history?.version === version;
  const undo = valid ? history.undo : [];
  const redo = valid ? history.redo : [];
  const office_id = calendars[0].office_id;
  const update = useMutation({
    mutationKey: ["calendar-edit", office_id],
    mutationFn: async ({ cells, single }: Edit): Promise<Batch> => {
      const starts = new Set(cells.map(c => monday(c.work_date)));
      const weeks = calendars.filter(w => starts.has(w.week_start))
        .map(w => ({ week_start: w.week_start, expected_updated_at: w.updated_at }));
      if (weeks.length !== starts.size) throw new Error("Tanggal di luar tampilan.");
      if (single) {
        const { employee_id, work_date } = single.before;
        const { updated_at } = await api.put<Week>(endpoints.shiftMatrix.cell, {
          office_id, employee_id, work_date, expected_updated_at: weeks[0].expected_updated_at, ...single.value,
        });
        return { weeks: [{ week_start: weeks[0].week_start, updated_at }], changed: 1, before: [single.before] };
      }
      return api.post<Batch>("shift-matrix/batch", { office_id, weeks, cells, preview: false });
    },
    onSuccess: (result, edit) => {
      close();
      if (!result.changed) return;
      const next = signature(calendars.map(w => result.weeks.find(item => item.week_start === w.week_start) ?? w));
      const inverse = { before: result.before, after: edit.cells };
      if (edit.direction === "undo") {
        setHistory({ version: next, undo: undo.slice(0, -1), redo: [...redo, undo[undo.length - 1]] });
      } else {
        setHistory({ version: next, undo: [...undo.slice(-49), inverse], redo: edit.direction ? redo.slice(0, -1) : [] });
      }
      if (!edit.single) toast({ title: `${result.changed} sel draf diperbarui`, variant: "success" });
    },
    onError: error => {
      if (error instanceof ApiError && error.status === 409) close();
      toast({ title: "Perubahan gagal", description: error instanceof ApiError ? error.message : "Periksa ulang draf.", variant: "error" });
    },
    onSettled: async () => { await invalidate(); },
  });
  return {
    version, update, canUndo: !!undo.length, canRedo: !!redo.length,
    undo: () => update.mutate({ cells: undo[undo.length - 1].before, direction: "undo" }),
    redo: () => update.mutate({ cells: redo[redo.length - 1].after, direction: "redo" }),
  };
}
