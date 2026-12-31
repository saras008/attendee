import { useState } from "react";
import { dateLabel } from "@/lib/timezone";
import { Button } from "@/components/ui/button";
const targets = { rekap: "Rekap", payroll: "Payroll", billing: "Billing" };
export type Discrepancy = {
  record_id: string | null;
  day: string;
  message: string;
  targets: (keyof typeof targets)[];
};

export function Discrepancies({
  items,
  office,
}: {
  items: Discrepancy[];
  office: string;
}) {
  const [limit, setLimit] = useState(10);
  if (!items.length) return null;
  return (
    <section className="space-y-2 py-2">
      <h4 className="font-semibold">Selisih dan dampaknya ({items.length})</h4>
      <ul className="divide-y rounded-lg border bg-white px-3">
        {items.slice(0, limit).map((item, index) => {
          const params = new URLSearchParams({
            office_id: office,
            date: item.day,
          });
          if (item.record_id) params.set("record_id", item.record_id);
          return (
            <li
              key={index}
              className="flex flex-wrap items-center justify-between gap-2 py-3"
            >
              <div>
                <p className="font-medium">{item.message}</p>
                <p
                  className={
                    item.targets.length ? "text-destructive" : "text-amber-800"
                  }
                >
                  {item.targets.length
                    ? "Menghambat " +
                      item.targets.map((t) => targets[t]).join(", ")
                    : "Peringatan administratif"}
                </p>
              </div>
              <a
                className="text-primary underline"
                href={"/attendance/live?" + params.toString()}
              >
                {item.record_id ? "Buka catatan" : "Periksa lokasi"} ·{" "}
                {dateLabel(item.day)}
              </a>
            </li>
          );
        })}
      </ul>
      {items.length > limit && (
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={() => setLimit(limit + 10)}
        >
          Tampilkan lagi
        </Button>
      )}
    </section>
  );
}
