import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import type { Employee } from "@/lib/api/types";
import { EmploymentReview } from "./employment-review";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), post: vi.fn(), delete: vi.fn() } }));

it("separates manual checks from automatic results and confirms the selected cutoff", async () => {
  const user = userEvent.setup();
  const employee: Employee = { id: "person", organization_id: "org", employee_number: "N1", full_name: "Uji", status: "active", service_line: "security" };
  vi.mocked(api.get).mockResolvedValue({
    period: 2, timezone: "Asia/Jakarta", checks: { Kontrak: null, Perangkat: false, Akun: true },
    roles: [], exits: [], work: { jadwal: [], tugas: [], bko: [], bawahan: [] }, findings: null,
  });
  render(<QueryClientProvider client={new QueryClient()}>
    <EmploymentReview employee={employee} scope="hr" />
  </QueryClientProvider>);
  expect(await screen.findByText("Tinjau")).toBeVisible();
  expect(screen.getByText("Belum")).toBeVisible();
  expect(screen.getByText("Terpenuhi")).toBeVisible();
  await user.type(screen.getByLabelText("Tanggal berhenti"), "2032-04-01");
  await user.click(screen.getByText("Tinjau penghentian"));
  expect(api.post).not.toHaveBeenCalled();
  await user.click(screen.getByText("Konfirmasi penghentian 2032-04-01"));
  await waitFor(() => expect(api.post).toHaveBeenCalledWith("employees/person/employment/exit", {effective_on:"2032-04-01"}));
});

it("shows the inclusive dates and cancels the displayed temporary manager only", async () => {
  const user = userEvent.setup();
  const employee: Employee = { id: "person", organization_id: "org", employee_number: "N1", full_name: "Uji", status: "active", service_line: "security" };
  vi.mocked(api.get).mockResolvedValue({
    period: 1, timezone: "Asia/Jakarta", checks: {}, roles: [], exits: [], findings: [],
    work: { jadwal: [], tugas: [], bko: [], bawahan: [], pending: 0 },
    acting: { id:"cover", name:"Wakil", start:"2031-03-31", end:"2031-04-01" },
  });
  render(<QueryClientProvider client={new QueryClient()}>
    <EmploymentReview employee={employee} scope="hr" />
  </QueryClientProvider>);
  expect(await screen.findByText(/Wakil · 2031-03-31 – 2031-04-01/)).toBeVisible();
  await user.click(screen.getByText("Akhiri penggantian"));
  expect(api.delete).toHaveBeenCalledWith("employees/person/employment/acting-manager/cover");
});
