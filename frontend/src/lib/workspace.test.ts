import { expect, it } from "vitest";
import { landing, legacyUrl, sidebar } from "./workspace";
import type { NavItem } from "./auth/permissions";

it("keeps only safe paging and dates on old links", () => {
  expect(
    legacyUrl("/audit", {
      page: "2",
      page_size: "50",
      date: "2026-12-01",
      q: "privat",
      next: "//external",
      token: "abaikan",
    }),
  ).toBe("/audit?page=2&page_size=50&date=2026-12-01");
  expect(legacyUrl("/settings", { page: ["2", "4"], page_size: "200" })).toBe(
    "/settings",
  );
});
it("resolves favorites and landing against the current menu only", () => {
  const items: NavItem[] = [
    { label: "Karyawan", href: "/employees", permission: "employees.read" },
  ];
  expect(landing(items, "/settings")).toBe("/employees");
  expect(landing(items, "//external")).toBe("/employees");
  expect(sidebar([{ title: "Organisasi", items }], ["/settings"])).toEqual([
    { title: "Sumber Daya Manusia", items },
  ]);
});
