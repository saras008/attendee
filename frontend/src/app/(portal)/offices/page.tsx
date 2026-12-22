"use client";

import { MapPreviewAction } from "@/components/shared/map-preview";
import { ResourceManager, type ResourceColumn } from "@/components/shared/resource-manager";
import { endpoints } from "@/lib/api/endpoints";
import { hasPermission } from "@/lib/auth/permissions";

const columns: ResourceColumn[] = [
  { key: "name", header: "Office" },
  { key: "code", header: "Code" },
  { key: "address", header: "Address" },
  {
    key: "coordinates",
    header: "Coordinates",
    cell: (row) => (
      <span className="font-mono text-xs">
        {Number(row.latitude).toFixed(5)}, {Number(row.longitude).toFixed(5)}
      </span>
    ),
  },
  {
    key: "geofence_radius",
    header: "Geofence",
    cell: (row) => `${row.geofence_radius ?? "—"} m`,
  },
];

export default function OfficesPage() {
  return (
    <ResourceManager
      title="Offices"
      description="Work locations, geofence coordinates, and override settings."
      endpoint={endpoints.offices.list}
      queryKey="offices"
      statusEndpoint={endpoints.offices.status}
      createPermission="offices.write"
      canWrite={hasPermission}
      searchPlaceholder="Search offices"
      fields={[
        { key: "name", label: "Office name", required: true, placeholder: "e.g. HQ North" },
        { key: "code", label: "Office code", required: true, placeholder: "e.g. HQ-NORTH" },
        { key: "address", label: "Address", type: "textarea", placeholder: "Street, city, state/province" },
        { key: "latitude", label: "Latitude", type: "number", required: true, placeholder: "e.g. 12.9716", help: "Required. Decimal degrees between -90 and 90." },
        { key: "longitude", label: "Longitude", type: "number", required: true, placeholder: "e.g. 77.5946", help: "Required. Decimal degrees between -180 and 180." },
        { key: "geofence_radius", label: "Geofence radius (m)", type: "number", defaultValue: 100, required: true, help: "Minimum 10m. Employees must be within this radius for valid GPS attendance." },
        {
          key: "weekly_scheduled_minutes_limit",
          label: "Batas jadwal mingguan (menit)",
          type: "number",
          defaultValue: 0,
          help: "Contoh 2.400 menit untuk 40 jam. Isi 0 jika tidak ada batas peringatan.",
        },
        { key: "geofence_override_enabled", label: "Allow geofence override", type: "boolean", help: "Enable only when policy allows manual/exception override." },
        {
          key: "timezone",
          label: "Timezone",
          type: "select",
          defaultValue: "Asia/Jakarta",
          options: [
            { value: "Asia/Jakarta", label: "WIB (UTC+7) — Jakarta/Sumatra/Java/Kalimantan Barat-Tengah" },
            { value: "Asia/Makassar", label: "WITA (UTC+8) — Sulawesi/Bali/Nusa Tenggara/Kalimantan Timur-Selatan-Utara" },
            { value: "Asia/Jayapura", label: "WIT (UTC+9) — Maluku/Papua" },
          ],
          help: "Zona waktu Indonesia untuk jadwal dan perhitungan absensi kantor ini.",
        },
        {
          key: "status",
          label: "Status",
          type: "select",
          defaultValue: "active",
          options: [
            { value: "active", label: "Active" },
            { value: "inactive", label: "Inactive" },
          ],
        },
      ]}
      columns={columns}
      extraActions={(row) => (
        <MapPreviewAction
          name={row.name}
          latitude={Number(row.latitude)}
          longitude={Number(row.longitude)}
        />
      )}
    />
  );
}
