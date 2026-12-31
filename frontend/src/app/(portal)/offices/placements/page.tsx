"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { EmployeePicker } from "@/components/shared/entity-pickers";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { useSession } from "@/hooks/use-session";
import { canAccessNavHref } from "@/lib/auth/permissions";
import DriverDirectory from "../../driver/directory";

export default function TeamPlacements() {
  const { session } = useSession();
  const canPlaceDriver = canAccessNavHref("/driver/placements", session?.permissions);
  const path = usePathname();
  const [service, setService] = useState(path === "/driver/placements" ? "driver" : "");
  const [employee, setEmployee] = useState("");

  return (
    <div className="space-y-5">
      <label className="flex flex-wrap items-center gap-3 text-sm font-medium">
        Jenis jasa
        <Select className="w-auto" value={service} onChange={(event) => {
          setService(event.target.value);
          setEmployee("");
        }}>
          <option value="">Pilih jenis jasa</option>
          <option value="security">Sekuriti</option>
          <option value="cleaning">Kebersihan</option>
          <option value="manpower">Tenaga kerja</option>
          {canPlaceDriver && <option value="driver">Driver</option>}
        </Select>
      </label>
      {service === "driver" && canPlaceDriver ? (
        <DriverDirectory placement />
      ) : service ? (
        <section className="max-w-xl space-y-3">
          <h1 className="text-xl font-semibold">Penempatan lokasi kerja</h1>
          <p className="text-sm text-muted-foreground">Pilih karyawan untuk melihat lokasi kerja dan penugasan di profilnya.</p>
          <EmployeePicker key={service} value={employee} onChange={setEmployee}
            params={{ service_line: service }} ariaLabel="Karyawan" placeholder="Pilih karyawan" />
          {employee && <Button asChild><Link href={`/employees/${employee}?tab=assignments`}>Buka penugasan</Link></Button>}
        </section>
      ) : (
        <p className="text-sm text-muted-foreground">Pilih jenis jasa untuk mengatur lokasi kerja tim.</p>
      )}
    </div>
  );
}
