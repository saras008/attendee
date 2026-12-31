import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import EmployeeDetailPage from "./page";

const employeeId = "fca38d2b-37a3-43f1-9318-62d854ae8017";
vi.mock("next/navigation", () => ({
  useParams: () => ({ id: employeeId }),
  useSearchParams: () => new URLSearchParams("tab=account"),
}));
vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({
    session: { permissions: { roles: ["hr_admin"], organization_ids: ["org"], office_ids: [] } },
    can: () => true,
  }),
}));
vi.mock("@/components/ui/toast", () => ({ useToast: () => ({ toast: vi.fn() }) }));
vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), post: vi.fn() }, ApiError: Error }));

it("lets HR grant Komandan regu from the roles array with an assigned site", async () => {
  const employeePath = `employees/${employeeId}`;
  vi.mocked(api.get).mockImplementation(async (path) => {
    if (path === "admin/roles") return [{ id: "role", name: "squad_leader", scope: "Lokasi" }];
    if (path === `${employeePath}/offices`) return [{ office_id: "site", office_name: "Site uji", is_primary: true }];
    if (path === `${employeePath}/account`) return {
      user_id: "account", email: "guard@example.com", is_active: true,
      roles: [{ id: "grant", name: "supervisor", organization_id: "org", office_id: null }],
    };
    return { organization_id: "org", full_name: "Petugas Uji", employee_number: "UJI-1", status: "active" };
  });
  vi.mocked(api.post).mockResolvedValue({});
  render(<QueryClientProvider client={new QueryClient()}><EmployeeDetailPage /></QueryClientProvider>);
  const user = userEvent.setup();
  await screen.findByRole("option", { name: "Komandan regu" });
  await user.selectOptions(screen.getByLabelText("Pilih peran"), "role");
  expect(screen.getByRole("button", { name: "Add role" })).toBeDisabled();
  await user.selectOptions(screen.getByLabelText("Lokasi peran"), "site");
  await user.click(screen.getByRole("button", { name: "Add role" }));
  await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Add role" }));
  await waitFor(() => expect(api.post).toHaveBeenCalledWith(
    `${employeePath}/account/roles`, { name: "squad_leader", organization_id: "org", office_id: "site" },
  ));
});

it("keeps the identifier read-only and separates employment, access and readiness", async () => {
  vi.mocked(api.get).mockImplementation(async path => {
    if (path.endsWith("/offices") || path === "admin/roles") return [];
    if (path.endsWith("/account")) return null;
    return {
      organization_id: "org", id: employeeId, full_name: "Petugas Uji", employee_number: "UJI-1",
      status: "active", service_line: "security", employment_status: "active", account_status: "inactive",
      readiness: "missing_account", employment_history: [
        { period: 1, employment_status: "terminated", effective_at: "2026-03-31T10:00:00Z", source: "change" },
      ],
    };
  });
  render(<QueryClientProvider client={new QueryClient()}><EmployeeDetailPage /></QueryClientProvider>);
  const user = userEvent.setup();
  expect(await screen.findByText("Akun · Nonaktif")).toBeVisible();
  expect(screen.getByText("Kesiapan · Perlu akun aktif")).toBeVisible();
  await user.click(screen.getByRole("tab", { name: "Riwayat kerja" }));
  expect(screen.getByText("Periode 1 · Berhenti")).toBeVisible();
  await user.click(screen.getByRole("tab", { name: "Profile" }));
  expect(screen.getByDisplayValue("UJI-1")).toHaveAttribute("readonly");
});
