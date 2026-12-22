import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/ui/toast";
import EmployeesPage from "./page";

const { get } = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("@/lib/api/client", () => ({ api: { get } }));
vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({
    can: () => true,
    session: { permissions: { roles: ["hr_admin"], organization_id: "org", organization_ids: ["org"], office_ids: [] } },
  }),
}));

it("shows the directory columns and filters account creation across the directory", async () => {
  get.mockImplementation((path: string) => path.endsWith("/overview") ? Promise.resolve({
    organizations: [{ organization_id: "org", organization_name: "Organisasi Uji" }],
    total_employees: 1, active_employees: 1, employees_without_office: 0, organizations_active: 1, organizations_total: 1,
  }) : Promise.resolve({
    items: [{
      id: "employee", full_name: "Sari Utama", employee_number: "EMP-01", service_line: "security",
      employment_type: "contract", status: "active", primary_office_name: "Gedung A",
    }],
    total: 1, pages: 1, page: 1, page_size: 20,
  }));
  const user = userEvent.setup();
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><EmployeesPage /></ToastProvider></QueryClientProvider>);
  const table = await screen.findByRole("table");
  expect(within(table).getByRole("link", { name: "Sari Utama" })).toHaveAttribute("href", "/employees/employee");
  expect(within(table).getByText("Gedung A")).toBeVisible();
  expect(within(table).queryByRole("columnheader", { name: "Kontrak" })).toBeNull();

  await user.click(screen.getByRole("button", { name: "Kolom" }));
  await user.click(await screen.findByRole("menuitem", { name: "Tampilkan kontrak" }));
  expect(within(table).getByRole("columnheader", { name: "Kontrak" })).toBeVisible();

  await user.click(screen.getByRole("button", { name: "Belum ada akun" }));
  await waitFor(() => expect(get).toHaveBeenCalledWith("employees", expect.objectContaining({
    params: expect.objectContaining({ has_account: false, page: 1 }),
  })));
  await user.click(screen.getByRole("button", { name: "Hapus filter Belum ada akun" }));
  expect(screen.getByRole("button", { name: "Belum ada akun" })).toHaveAttribute("aria-pressed", "false");
});
