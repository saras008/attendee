import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { BulkAccountDialog } from "./bulk-account-dialog";
import { api } from "@/lib/api/client";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), post: vi.fn() } }));

it("validates selected employees and reveals initial passwords only after creation", async () => {
  vi.mocked(api.get).mockResolvedValue({
    items: [{ id: "e1", employee_number: "E1", full_name: "Staf Uji", email: "work@example.com" }],
    pages: 1,
  });
  vi.mocked(api.post).mockResolvedValueOnce([
    { employee_id: "e1", status: "ready", email: "work@example.com" },
  ]).mockResolvedValueOnce([
    { employee_id: "e1", status: "created", email: "work@example.com", initial_password: "Test-Result-Only!" },
  ]);
  const onCreated = vi.fn();
  render(<QueryClientProvider client={new QueryClient()}>
    <BulkAccountDialog organizations={[{ id: "o1", name: "Org Uji" }]} initialOrganization="o1"
      scopeKey="hr" onClose={vi.fn()} onCreated={onCreated} />
  </QueryClientProvider>);
  fireEvent.click(await screen.findByRole("button", { name: "Pilih karyawan di halaman ini" }));
  fireEvent.change(screen.getByLabelText("Role Staf Uji"), { target: { value: "supervisor" } });
  fireEvent.click(screen.getByRole("button", { name: "Validasi akun" }));
  const commit = await screen.findByRole("button", { name: "Buat 1 akun yang siap" });
  expect(screen.queryByText("Test-Result-Only!")).not.toBeInTheDocument();
  fireEvent.click(commit);
  expect(await screen.findByText("Test-Result-Only!")).toBeInTheDocument();
  expect(api.post).toHaveBeenLastCalledWith("employees/accounts/bulk", {
    organization_id: "o1", dry_run: false,
    employees: [{ employee_id: "e1", role: "supervisor", email: "work@example.com", office_id: undefined }],
  });
  expect(onCreated).toHaveBeenCalledOnce();
});


it("retries failed rows without resubmitting or losing credentials for successful rows", async () => {
  vi.mocked(api.get).mockResolvedValue({ total: 2, pages: 1, items: [
    { id: "e1", employee_number: "E1", full_name: "Staf Satu", email: "one@example.com" },
    { id: "e2", employee_number: "E2", full_name: "Staf Dua", email: "two@example.com" },
  ] });
  vi.mocked(api.post).mockResolvedValueOnce([
    { employee_id: "e1", status: "ready" }, { employee_id: "e2", status: "ready" },
  ]).mockResolvedValueOnce([
    { employee_id: "e1", status: "created", initial_password: "First-Test-Only!" },
    { employee_id: "e2", status: "failed", reason: "Email baru saja digunakan." },
  ]).mockResolvedValueOnce([{ employee_id: "e2", status: "ready" }]);
  render(<QueryClientProvider client={new QueryClient()}>
    <BulkAccountDialog organizations={[{ id: "o1", name: "Org Uji" }]} initialOrganization="o1"
      scopeKey="hr" onClose={vi.fn()} onCreated={vi.fn()} />
  </QueryClientProvider>);
  fireEvent.click(await screen.findByRole("button", { name: "Pilih karyawan di halaman ini" }));
  fireEvent.click(screen.getByRole("button", { name: "Validasi akun" }));
  fireEvent.click(await screen.findByRole("button", { name: "Buat 2 akun yang siap" }));
  fireEvent.click(await screen.findByRole("button", { name: "Perbaiki dan coba ulang 1 akun" }));
  expect(screen.getByText("First-Test-Only!")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Validasi akun" }));
  expect(await screen.findByRole("button", { name: "Buat 1 akun yang siap" })).toBeInTheDocument();
  expect(api.post).toHaveBeenLastCalledWith("employees/accounts/bulk", expect.objectContaining({
    dry_run: true, employees: [expect.objectContaining({ employee_id: "e2" })],
  }));
});
