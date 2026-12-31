import { Select } from "@/components/ui/select";

export type MonitoringClient = { id: string; name: string };

export function MonitoringClientFilter({ clients = [], value, onChange, disabled }: {
  clients?: MonitoringClient[];
  value: string;
  onChange: (id: string) => void;
  disabled?: boolean;
}) {
  return (
    <label className="grid min-w-0 gap-1 text-sm">
      Klien
      <Select aria-label="Klien" className="w-full min-w-0" value={value} disabled={disabled}
        onChange={(event) => onChange(event.target.value)}>
        <option value="">Semua klien</option>
        {value && !clients.some((client) => client.id === value) && <option value={value}>Klien terpilih</option>}
        {clients.map((client) => <option key={client.id} value={client.id}>{client.name}</option>)}
      </Select>
    </label>
  );
}
