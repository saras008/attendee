import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import type { Employee } from "@/lib/api/types";
import { EmployeePicker } from "@/components/shared/entity-pickers";
import { PlacementHistory } from "./placement-history";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), post: vi.fn(), delete: vi.fn() } }));

it("distinguishes an unavailable employee directory from an empty search", async () => {
  vi.mocked(api.get).mockRejectedValueOnce(new Error("503")).mockResolvedValueOnce({ items: [] });
  const user = userEvent.setup();
  render(<QueryClientProvider client={new QueryClient()}>
    <EmployeePicker value="" onChange={vi.fn()} />
  </QueryClientProvider>);
  await user.click(screen.getByRole("combobox"));
  expect(await screen.findByRole("alert")).toHaveTextContent("Daftar gagal dimuat");
  expect(screen.queryByText("No matches found.")).toBeNull();
  await user.click(screen.getByText("Coba lagi"));
  expect(await screen.findByText("No matches found.")).toBeVisible();
});

it("shows impact before confirming a transfer and sends the reviewed preview", async () => {
  const user = userEvent.setup();
  const employee: Employee = { id: "person", organization_id: "org", employee_number: "N1", full_name: "Uji", status: "active", service_line: "security" };
  vi.mocked(api.get).mockImplementation(async path => path === "offices"
    ? { items: [{ id: "site", name: "Gedung Baru", code: "BARU" }] } : []);
  const preview = { from: { name: "Gedung Lama" }, to: "Gedung Baru", timezone: "Asia/Jakarta", duties: [], patterns: [], daily: [],
    replacement: 0, bko: 0, open: 0, pending: 0, old_grants: [], access_before: [], access_after: [], policies: ["ORG v2"] };
  vi.mocked(api.post).mockResolvedValueOnce(preview).mockResolvedValueOnce({ state: "scheduled" });
  render(<QueryClientProvider client={new QueryClient()}>
    <PlacementHistory employee={employee} scope="hr" />
  </QueryClientProvider>);
  await user.click(await screen.findByRole("combobox"));
  await user.click(await screen.findByText(/Gedung Baru/));
  await user.type(screen.getByLabelText("Tanggal efektif"), "2031-04-01");
  await user.click(screen.getByText("Periksa dampak"));
  expect(await screen.findByText(/ORG v2/)).toBeVisible();
  expect(api.post).toHaveBeenCalledTimes(1);
  await user.click(screen.getByText("Konfirmasi mutasi"));
  await waitFor(() => expect(api.post).toHaveBeenLastCalledWith("employees/person/placements",
    { office_id: "site", effective_on: "2031-04-01", preview }));
});
