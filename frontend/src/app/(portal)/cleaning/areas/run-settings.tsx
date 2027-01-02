"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api/client";

export function RunSettings({
  task,
}: {
  task: { id: string; planned_end: string; planned_start: string };
}) {
  const client = useQueryClient();
  const [minutes, setMinutes] = useState("60");
  const [series] = useState(() => crypto.randomUUID());
  const count = Math.ceil(
    (Date.parse(task.planned_end) - Date.parse(task.planned_start)) /
      60000 /
      Number(minutes),
  );
  const save = useMutation({
    mutationFn: () =>
      api.post(`cleaning/area-assignments/${task.id}/runs`, {
        minutes: Number(minutes),
        series,
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["cleaning"] }),
  });
  return (
    <details className="my-2 space-y-2 text-sm">
      <summary className="cursor-pointer text-primary">
        Bagi jadwal berulang
      </summary>
      <label>
        Interval (menit)
        <Input
          type="number"
          min={1}
          max={1440}
          value={minutes}
          onChange={(e) => setMinutes(e.target.value)}
        />
      </label>
      <p>
        {count >= 2 && count <= 48
          ? `${count} pelaksanaan sampai batas jadwal. Tim tetap sama.`
          : "Pilih interval untuk 2–48 pelaksanaan."}
      </p>
      <Button
        size="sm"
        disabled={
          save.isPending ||
          !(count >= 2 && count <= 48 && Number.isInteger(Number(minutes)))
        }
        onClick={() => save.mutate()}
      >
        Bagi jadwal
      </Button>
      {save.isError && <p role="alert">{save.error.message}</p>}
    </details>
  );
}

export type Rubric = {
  version: number;
  minimum: number;
  critical: string[];
  weights: Record<string, number>;
};

export function RubricSettings({
  task,
}: {
  task: {
    id: string;
    checklist_items: { code: string; label: string }[];
    rubric?: Rubric | null;
  };
}) {
  const client = useQueryClient();
  const [minimum, setMinimum] = useState(task.rubric?.minimum ?? 80);
  const [critical, setCritical] = useState(task.rubric?.critical ?? []);
  const [weights, setWeights] = useState<Record<string, number>>(
    () =>
      task.rubric?.weights ??
      Object.fromEntries(
        task.checklist_items.map(({ code }, i) => [
          code,
          Math.floor(100 / task.checklist_items.length) +
            Number(i < 100 % task.checklist_items.length),
        ]),
      ),
  );
  const total = Object.values(weights).reduce((a, b) => a + b, 0);
  const save = useMutation({
    mutationFn: () =>
      api.put(`cleaning/area-assignments/${task.id}/rubric`, {
        minimum,
        critical,
        weights,
        version: task.rubric?.version ?? 0,
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["cleaning"] }),
  });
  if (!task.checklist_items.length) return null;
  return (
    <details className="space-y-2 text-sm">
      <summary className="cursor-pointer text-primary">
        Bobot inspeksi {task.rubric && "v" + task.rubric.version}
      </summary>
      <label>
        Batas lulus
        <Input
          type="number"
          min={1}
          max={100}
          value={minimum}
          onChange={(e) => setMinimum(Number(e.target.value))}
        />
      </label>
      {task.checklist_items.map(({ code, label }) => (
        <div key={code}>
          <label>
            Bobot {label}
            <Input
              type="number"
              min={1}
              max={100}
              value={weights[code]}
              onChange={(e) =>
                setWeights({ ...weights, [code]: Number(e.target.value) })
              }
            />
          </label>
          <label>
            <input
              type="checkbox"
              checked={critical.includes(code)}
              onChange={(e) =>
                setCritical(
                  e.target.checked
                    ? [...critical, code]
                    : critical.filter((c) => c !== code),
                )
              }
            />{" "}
            Kritis
          </label>
        </div>
      ))}
      <p>Total {total}/100 · Item kritis gagal wajib dikerjakan ulang.</p>
      <Button
        size="sm"
        disabled={
          save.isPending ||
          total !== 100 ||
          minimum < 1 ||
          minimum > 100 ||
          Object.values(weights).some((n) => n < 1)
        }
        onClick={() => save.mutate()}
      >
        Simpan bobot
      </Button>
      {save.isError && <p role="alert">{save.error.message}</p>}
    </details>
  );
}
