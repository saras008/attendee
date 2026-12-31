import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { Discrepancies } from "./discrepancies";

it("membedakan penghambat biaya dari peringatan dan menautkan tanggal tugas", () => {
  render(
    <Discrepancies
      office="site"
      items={[
        {
          record_id: "record",
          day: "2026-02-28",
          message: "Lembur belum diputuskan",
          targets: ["payroll", "billing"],
        },
        {
          record_id: null,
          day: "2026-03-01",
          message: "Periksa dasar jadwal",
          targets: [],
        },
      ]}
    />,
  );
  screen.getByText("Menghambat Payroll, Billing");
  screen.getByText("Peringatan administratif");
  expect(screen.getByRole("link", { name: /Buka catatan/ })).toHaveAttribute(
    "href",
    "/attendance/live?office_id=site&date=2026-02-28&record_id=record",
  );
  expect(screen.getByRole("link", { name: /Periksa lokasi/ })).toHaveAttribute(
    "href",
    "/attendance/live?office_id=site&date=2026-03-01",
  );
});
