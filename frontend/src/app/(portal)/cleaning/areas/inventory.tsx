"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { api } from "@/lib/api/client";

const actions = {
  use: "Pemakaian",
  refill: "Isi ulang",
  request: "Minta isi ulang",
  damaged: "Rusak",
  maintenance: "Perawatan",
  ready: "Siap pakai",
  replaced: "Diganti",
};
type Action = keyof typeof actions;
interface Item {
  id: string;
  name: string;
  equipment: boolean;
  unit: string;
  stock: number;
  minimum: number;
  low: boolean;
  condition: Action;
}
type Stock = {
  items: Item[];
  events: {
    name: string;
    action: Action;
    quantity: number;
    note?: string;
    created_at: string;
  }[];
};

function SupplyRow({ item, url }: { item: Item; url: string }) {
  const [action, setAction] = useState<Action>(
    item.equipment ? "damaged" : "use",
  );
  const [amount, setAmount] = useState(1);
  const [note, setNote] = useState("");
  const [key, setKey] = useState(() => crypto.randomUUID());
  const client = useQueryClient();
  const options: Action[] = item.equipment
    ? ["damaged", "maintenance", "ready", "replaced"]
    : ["use", "request", "refill"];
  const record = useMutation({
    mutationFn: () =>
      api.post(url + "/events", {
        supply_id: item.id,
        key,
        action,
        quantity: item.equipment ? 0 : amount,
        note,
      }),
    onSuccess: () => {
      setKey(crypto.randomUUID());
      setNote("");
      return client.invalidateQueries({ queryKey: ["cleaning", "inventory"] });
    },
  });
  return (
    <li className="space-y-2 border-t py-3">
      <p>
        <strong>{item.name}</strong> · {item.stock} {item.unit} ·{" "}
        {item.equipment ? actions[item.condition] : "Minimum " + item.minimum}
        {item.low && (
          <strong role="alert" className="ml-2 text-red-700">
            Stok menipis
          </strong>
        )}
      </p>
      <div className="flex flex-wrap items-end gap-2">
        <label>
          Tindakan
          <Select
            value={action}
            disabled={record.isPending}
            onChange={(e) => setAction(e.target.value as Action)}
          >
            {options.map((k) => (
              <option key={k} value={k}>
                {actions[k]}
              </option>
            ))}
          </Select>
        </label>
        {!item.equipment && (
          <label>
            Jumlah
            <Input
              type="number"
              min={1}
              value={amount}
              disabled={record.isPending}
              onChange={(e) => setAmount(e.target.valueAsNumber || 0)}
            />
          </label>
        )}
        <label>
          Catatan
          <Input
            value={note}
            maxLength={400}
            disabled={record.isPending}
            onChange={(e) => setNote(e.target.value)}
          />
        </label>
        <Button
          variant="outline"
          disabled={record.isPending || amount < 1}
          onClick={() => record.mutate()}
        >
          Catat perubahan
        </Button>
      </div>
      {record.isError && <p role="alert">{record.error.message}</p>}
      {record.isSuccess && <p role="status">Perubahan tercatat.</p>}
    </li>
  );
}

export function Inventory({
  office,
  scope,
}: {
  office: string;
  scope?: string;
}) {
  const url = "cleaning/supplies/" + office;
  const [open, setOpen] = useState(false);
  const client = useQueryClient();
  const items = useQuery({
    queryKey: ["cleaning", "inventory", scope, office],
    queryFn: ({ signal }) => api.get<Stock>(url, { signal }),
    enabled: open,
    retry: false,
  });
  const add = useMutation({
    mutationFn: (data: FormData) =>
      api.post(url, {
        name: data.get("name"),
        unit: data.get("unit"),
        equipment: data.has("equipment"),
        stock: Number(data.get("stock")),
        minimum: Number(data.get("minimum")),
      }),
    onSuccess: () =>
      client.invalidateQueries({ queryKey: ["cleaning", "inventory"] }),
  });
  return (
    <details
      onToggle={(e) => setOpen(e.currentTarget.open)}
      className="space-y-3 rounded-lg border bg-white p-4 text-sm"
    >
      <summary className="cursor-pointer font-semibold">
        Bahan dan peralatan
      </summary>
      {items.isError ? (
        <p role="alert">
          Persediaan tidak tersedia. Periksa akses dan kontrak lokasi.
        </p>
      ) : items.isPending ? (
        <p>Memuat persediaan…</p>
      ) : (
        <>
          <form
            className="flex flex-wrap items-end gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              const form = e.currentTarget;
              add.mutate(new FormData(form), { onSuccess: () => form.reset() });
            }}
          >
            <label>
              Nama barang
              <Input required name="name" maxLength={120} />
            </label>
            <label>
              Satuan
              <Input required name="unit" maxLength={24} />
            </label>
            <label>
              Stok awal
              <Input required name="stock" type="number" min={0} />
            </label>
            <label>
              Minimum
              <Input
                required
                name="minimum"
                type="number"
                min={0}
                defaultValue="0"
              />
            </label>
            <label>
              <input type="checkbox" name="equipment" /> Peralatan
            </label>
            <Button type="submit" disabled={add.isPending}>
              Tambah barang
            </Button>
          </form>
          {add.isError && <p role="alert">{add.error.message}</p>}
          {!items.data.items.length && <p>Belum ada barang di lokasi ini.</p>}
          <ul>
            {items.data.items.map((item) => (
              <SupplyRow key={item.id} item={item} url={url} />
            ))}
          </ul>
          <h3 className="font-medium">Riwayat terbaru</h3>
          <ol>
            {items.data.events.map((row, i) => (
              <li key={i}>
                {new Date(row.created_at).toLocaleString("id-ID")} · {row.name}{" "}
                · {actions[row.action]} {row.quantity || ""} {row.note}
              </li>
            ))}
          </ol>
        </>
      )}
    </details>
  );
}

export function AreaLabel({ id, enabled }: { id: string; enabled: boolean }) {
  const [photos, setPhotos] = useState(false);
  const client = useQueryClient();
  const issue = useMutation({
    gcTime: 0,
    mutationFn: async (active: boolean) => {
      const qr = await import("qrcode");
      const { value } = await api.put<{ value: string | null }>(
        "cleaning/areas/" + id + "/qr",
        { enabled: active, photos_required: photos },
      );
      return value ? qr.toDataURL(value, { width: 480 }) : null;
    },
    onSuccess: () =>
      client.invalidateQueries({ queryKey: ["cleaning", "areas"] }),
  });
  return (
    <details className="py-1">
      <summary className="cursor-pointer">
        QR {enabled ? "aktif" : "nonaktif"}
      </summary>
      <p className="max-w-xs text-xs">
        QR baru membatalkan label lama, termasuk kiriman luring yang belum
        diterima. Simpan label setelah terbit.
      </p>
      <label>
        <input
          type="checkbox"
          checked={photos}
          onChange={(e) => setPhotos(e.target.checked)}
        />{" "}
        Foto sebelum dan sesudah wajib
      </label>
      <div className="flex flex-wrap gap-1">
        <Button
          variant="outline"
          size="sm"
          disabled={issue.isPending}
          onClick={() => issue.mutate(true)}
        >
          {enabled ? "Ganti label QR" : "Aktifkan QR"}
        </Button>
        {enabled && (
          <Button
            variant="outline"
            size="sm"
            disabled={issue.isPending}
            onClick={() => issue.mutate(false)}
          >
            Matikan QR
          </Button>
        )}
      </div>
      {issue.isError && <p role="alert">{issue.error.message}</p>}
      {issue.data && (
        <a
          download={"area-" + id + ".png"}
          className="text-primary underline"
          href={issue.data}
        >
          Unduh label area
        </a>
      )}
    </details>
  );
}
