"use client";
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type { ShiftMatrixResponse } from "@/lib/api/types";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { dateLabel } from "@/lib/timezone";

const presets = [
  ["6 kerja · 1 libur", "000000-"],
  ["5 kerja · 2 libur", "00000--"],
  ["4 kerja · 2 libur", "0000--"],
  ["2 pagi · 2 malam · 2 libur", "0011--"],
  ["2 pagi · 2 siang · 2 malam · 2 libur", "001122--"],
  ["Shift tetap", "0"],
  ["Kustom", "custom"],
] as const;
type Props = {
  office: string;
  week: string;
  matrix: ShiftMatrixResponse;
  selected: string[];
  scope: string;
};
type Result = {
  preview_hash: string;
  filled: number;
  skipped: number;
  cells: { employee_id: string; work_date: string; shift_id: string | null }[];
};
export function RotationPlanner(props: Props) {
  return (
    <RotationSession
      key={JSON.stringify([
        props.scope,
        props.office,
        props.week,
        props.selected,
      ])}
      {...props}
    />
  );
}
function RotationSession(props: Props) {
  const [notice, setNotice] = useState("");
  return (
    <>
      <Planner key={props.matrix.updated_at} setNotice={setNotice} {...props} />
      {notice && <p role="status">{notice}</p>}
    </>
  );
}
function Planner({
  office,
  week,
  matrix,
  selected,
  setNotice,
}: Props & { setNotice: (value: string) => void }) {
  const cache = useQueryClient();
  const shifts = matrix.shifts.filter((s) => s.active);
  const [pattern, setPattern] = useState("00000--");
  const [anchor, setAnchor] = useState(week);
  const [ids, setIds] = useState<string[]>([]);
  const [custom, setCustom] = useState([""]);
  const [preview, setPreview] = useState<Result | null>(null);
  const manual = pattern === "custom";
  const count = manual
    ? custom.length
    : Math.max(...Array.from(pattern, (c) => (c === "-" ? -1 : Number(c)))) + 1;
  const slots = manual
    ? custom
    : Array.from({ length: count }, (_, i) => ids[i] ?? "");
  const cycle = manual
    ? custom.map((x) => (x === "off" ? null : x))
    : Array.from(pattern, (c) => (c === "-" ? null : slots[Number(c)]));
  const current = matrix.office_id === office && matrix.week_start === week;
  const update = useMutation({
    mutationKey: ["rotation-edit", office],
    mutationFn: (apply: boolean) =>
      api.post<Result>("shift-matrix/rotation", {
        office_id: office,
        week_start: week,
        employee_ids: selected,
        cycle_start: anchor,
        cycle,
        expected_updated_at: matrix.updated_at,
        preview: !apply,
        ...(apply && preview
          ? {
              preview_hash: preview.preview_hash,
              expected_filled: preview.filled,
            }
          : {}),
      }),
    retry: false,
    onMutate: () => setNotice(""),
    onSuccess: async (data, apply) => {
      if (!apply) {
        setPreview(data);
        return;
      }
      setPreview(null);
      setNotice("Draf rotasi tersimpan.");
      await cache.invalidateQueries({ queryKey: ["shift-matrix"] });
    },
    onError: async (err) => {
      setPreview(null);
      if ("status" in err && err.status === 409) {
        setNotice("Draf berubah. Buat pratinjau baru.");
        await cache.invalidateQueries({ queryKey: ["shift-matrix"] });
      }
    },
  });
  const reset = () => {
    setPreview(null);
    setNotice("");
    update.reset();
  };
  const names = new Map(
    matrix.rows.map((row) => [row.employee_id, row.full_name]),
  );
  return (
    <details className="rounded-lg border bg-white p-4 text-sm">
      <summary className="cursor-pointer font-semibold">Pola rotasi</summary>
      <p className="my-3">
        Pilih personel di matriks mingguan. Rotasi hanya mengisi sel kosong pada
        minggu ini. Sel terisi, OFF, izin dan hari libur perusahaan dilewati.
      </p>
      <fieldset disabled={update.isPending} className="space-y-3">
        <div className="flex flex-wrap gap-3">
          <label className="grid gap-1">
            Pola siklus
            <Select
              value={pattern}
              onChange={(e) => {
                reset();
                setPattern(e.target.value);
                setIds([]);
              }}
            >
              {presets.map(([label, key]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </Select>
          </label>
          <label className="grid gap-1">
            Hari pertama siklus
            <input
              type="date"
              className="rounded border p-2"
              value={anchor}
              onChange={(e) => {
                reset();
                setAnchor(e.target.value);
              }}
            />
          </label>
        </div>
        <div className="grid gap-2 sm:grid-cols-3">
          {slots.map((value, i) => (
            <label className="grid gap-1" key={i}>
              {manual
                ? "Hari " + (i + 1)
                : count === 1
                  ? "Shift kerja"
                  : (count === 2
                      ? ["Pagi", "Malam"]
                      : ["Pagi", "Siang", "Malam"])[i]}
              <Select
                value={value}
                onChange={(e) => {
                  reset();
                  (manual ? setCustom : setIds)(
                    slots.map((x, j) => (j === i ? e.target.value : x)),
                  );
                }}
              >
                <option value="">Pilih template</option>
                {manual && <option value="off">OFF</option>}
                {shifts.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} · {s.start_time.slice(0, 5)}–
                    {s.end_time.slice(0, 5)}
                  </option>
                ))}
              </Select>
            </label>
          ))}
        </div>
        {manual && (
          <div className="flex gap-2">
            <Button
              variant="outline"
              disabled={custom.length >= 56}
              onClick={() => {
                reset();
                setCustom([...custom, ""]);
              }}
            >
              Tambah hari
            </Button>
            <Button
              variant="outline"
              disabled={custom.length === 1}
              onClick={() => {
                reset();
                setCustom(custom.slice(0, -1));
              }}
            >
              Hapus hari terakhir
            </Button>
          </div>
        )}
        <Button
          variant="outline"
          disabled={
            !current ||
            !anchor ||
            !selected.length ||
            slots.some((x) => !x) ||
            !cycle.some(Boolean)
          }
          onClick={() => update.mutate(false)}
        >
          Pratinjau rotasi ({selected.length})
        </Button>
        {preview && (
          <div className="space-y-2">
            <p>
              {preview.filled} sel akan diisi · {preview.skipped} dilewati
            </p>
            <ul className="max-h-56 divide-y overflow-auto">
              {preview.cells.map((item) => (
                <li className="py-1" key={item.employee_id + item.work_date}>
                  {names.get(item.employee_id) ??
                    "Personel pilihan " +
                      (selected.indexOf(item.employee_id) + 1)}{" "}
                  · {dateLabel(item.work_date)} ·{" "}
                  {item.shift_id
                    ? (shifts.find((s) => s.id === item.shift_id)?.name ??
                      "Template tidak tersedia")
                    : "OFF"}
                </li>
              ))}
            </ul>
            <Button
              disabled={!preview.filled || !current}
              onClick={() => update.mutate(true)}
            >
              Terapkan ke draf
            </Button>
          </div>
        )}
      </fieldset>
      {update.isError && (
        <p role="alert" className="text-red-700">
          {update.error.message}
        </p>
      )}
    </details>
  );
}
