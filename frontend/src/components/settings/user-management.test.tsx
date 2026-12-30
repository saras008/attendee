import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { UserManagement } from "@/components/settings/user-management";
import { api } from "@/lib/api/client";

vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({ session: { permissions: { is_super_admin: false, organization_id: "org-1", roles: ["hr_admin"] } } }),
}));
vi.mock("@/components/ui/toast", () => ({ useToast: () => ({ toast: vi.fn() }) }));
vi.mock("@/components/shared/entity-pickers", () => ({
  OfficePicker: ({ ariaLabel, onChange }: { ariaLabel: string; onChange: (v: string) => void }) => (
    <button type="button" onClick={() => onChange("office-1")}>{ariaLabel} pilih</button>
  ),
  EmployeePicker: ({ ariaLabel, onChange }: { ariaLabel: string; onChange: (v: string) => void }) => (
    <button type="button" onClick={() => onChange("emp-1")}>{ariaLabel} pilih</button>
  ),
  OrganizationPicker: () => null,
}));
vi.mock("@/lib/api/client", () => ({
  api: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() },
}));

const pagedUsers = {
  items: [
    {
      id: "u-1",
      organization_id: "org-1",
      email: "sari@example.com",
      full_name: "Sari Wulandari",
      is_active: true,
      created_at: "2025-01-01T00:00:00Z",
      employee_id: null,
      employee_number: null,
      work_office_names: ["Gedung Operasional"],
      roles: [{ id: "r-1", name: "supervisor", organization_id: "org-1", office_name: "Sudirman Tower" }],
    },
  ],
  total: 1,
  page: 1,
  page_size: 20,
  pages: 1,
};

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <UserManagement />
    </QueryClientProvider>,
  );
}

describe("UserManagement", () => {
  beforeEach(() => {
    vi.mocked(api.get).mockResolvedValue(pagedUsers);
    vi.mocked(api.post).mockResolvedValue({});
  });

  it("shows the user's role label and placement site in the table", async () => {
    renderPage();
    const row = (await screen.findByText("Sari Wulandari")).closest("tr");
    expect(row).not.toBeNull();
    expect(within(row!).getByText("Supervisor")).toBeInTheDocument();
    expect(within(row!).getByText("Gedung Operasional")).toBeInTheDocument();
    expect(within(row!).getByText("Supervisor · Sudirman Tower")).toBeInTheDocument();
  });

  it("combines advanced filters on the API and can reset them", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(screen.getByRole("button", { name: "Filter lainnya" }));
    await user.selectOptions(screen.getByLabelText("Lini layanan"), "cleaning");
    await user.selectOptions(screen.getByLabelText("Perangkat"), "false");
    await user.selectOptions(screen.getByLabelText("Cakupan peran"), "multiple_sites");
    await user.selectOptions(screen.getByLabelText("Login terakhir"), "60");
    await waitFor(() => expect(api.get).toHaveBeenCalledWith("admin/users", {
      params: expect.objectContaining({ page: 1, service_line: "cleaning", device_bound: "false", access_scope: "multiple_sites", last_login: "60" }),
    }));
    await user.click(screen.getByRole("button", { name: "Reset filter" }));
    await waitFor(() => expect(api.get).toHaveBeenCalledWith("admin/users", {
      params: expect.objectContaining({ page: 1, service_line: undefined, device_bound: undefined, access_scope: undefined, last_login: undefined }),
    }));
  });

  it("can switch an empty role grant search to the same work location", async () => {
    vi.mocked(api.get).mockImplementation(async (_path, options) => options?.params?.office_id
      ? { ...pagedUsers, items: [], total: 0, pages: 0 }
      : pagedUsers);
    const user = userEvent.setup();
    renderPage();
    await user.click(screen.getByRole("button", { name: "Filter lainnya" }));
    await user.selectOptions(screen.getByLabelText("Lini layanan"), "cleaning");
    await user.click(screen.getByRole("button", { name: "Lokasi pemberian peran pilih" }));
    expect(await screen.findByText("Tidak ada akun yang cocok")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Cari berdasarkan lokasi kerja" }));
    await waitFor(() => expect(api.get).toHaveBeenCalledWith("admin/users", {
      params: expect.objectContaining({ work_office_id: "office-1", office_id: undefined, service_line: "cleaning" }),
    }));
    expect(await screen.findByText("Sari Wulandari")).toBeInTheDocument();
  });

  it("creates a cleaning supervisor scoped to the selected site", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Sari Wulandari");

    await user.click(screen.getByRole("button", { name: /Tambah Pengguna/ }));
    await user.type(screen.getByLabelText("Nama Lengkap"), "Budi Santoso");
    await user.type(screen.getByLabelText("Email"), "budi@example.com");
    await user.type(screen.getByLabelText("Password sementara"), "Sup3r-Secret-Pass");
    await user.selectOptions(screen.getByLabelText("Peran"), "cleaning_supervisor");
    await user.click(screen.getByRole("button", { name: "Site / Cabang pilih" }));
    await user.click(screen.getByRole("button", { name: "Karyawan pilih" }));
    await user.click(screen.getByRole("button", { name: "Buat Akun" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledTimes(1));
    expect(vi.mocked(api.post).mock.calls[0][1]).toMatchObject({
      email: "budi@example.com",
      employee_id: "emp-1",
      organization_id: "org-1",
      roles: [{ name: "supervisor", organization_id: "org-1", office_id: "office-1" }],
    });
  });

  it("resets a user's password from the account actions", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Sari Wulandari");

    await user.click(screen.getByRole("button", { name: "Reset password" }));
    await user.type(screen.getByLabelText("Password baru"), "Brand-New-Password-123!");
    await user.click(screen.getByRole("button", { name: "Reset password" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith(
      "admin/users/u-1/reset-password",
      { new_password: "Brand-New-Password-123!" },
    ));
  });

  it("shows the bound device and requires a reason before resetting it", async () => {
    vi.mocked(api.get).mockImplementation(async (path) =>
      path === "admin/users/u-1/device" ? { device_label: "Android test phone" } : pagedUsers,
    );
    const user = userEvent.setup();
    renderPage();

    await user.click(await screen.findByRole("button", { name: "Kelola perangkat Sari Wulandari" }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText(/Android test phone/)).toBeInTheDocument();
    const reset = within(dialog).getByRole("button", { name: "Reset perangkat" });
    expect(reset).toBeDisabled();
    await user.type(within(dialog).getByLabelText("Alasan reset"), "Ponsel diganti");
    await user.click(reset);
    await waitFor(() => expect(api.post).toHaveBeenCalledWith(
      "admin/users/u-1/device/reset",
      { reason: "Ponsel diganti" },
    ));
    await waitFor(() => expect(dialog).not.toBeInTheDocument());
  });
});

it("requires a reason and sends the decision for the independent recovery only", async () => {
  const user = userEvent.setup();
  const request = { id: "a1204123", name: "Personel uji", organization: "Unit A", date: "2026-10-01T00:00:00Z",
    state: "pending", kind: "recovery", independent: true };
  vi.mocked(api.get).mockImplementation(async path => path === "/admin/devices"
    ? { fresh_mfa: true, items: [request, { ...request, id: "a1204124", independent: false }], next_cursor: null } : pagedUsers);
  vi.mocked(api.post).mockResolvedValue({});
  renderPage();
  await user.click(screen.getByRole("button", { name: "Manajemen Perangkat" }));
  await user.click(await screen.findByRole("button", { name: "Setujui" }));
  const dialog = within(screen.getByRole("dialog"));
  const submit = dialog.getByRole("button", { name: "Setujui" });
  expect(submit).toBeDisabled();
  await user.type(dialog.getByLabelText("Alasan tindakan"), "Verifikasi selesai");
  await user.click(submit);
  await waitFor(() => expect(api.post).toHaveBeenCalledWith("/admin/device-requests/a1204123/decision",
    { approve: true, reason: "Verifikasi selesai" }));
});

it("offers suspension but hides privileged decisions without fresh MFA", async () => {
  const user = userEvent.setup();
  vi.mocked(api.get).mockImplementation(async path => path === "/admin/devices"
    ? { fresh_mfa: false, items: [{ id: "binding", name: "Uji", state: "active", date: "2026-10-01T00:00:00Z" }], next_cursor: null }
    : pagedUsers);
  renderPage();
  await user.click(screen.getByRole("button", { name: "Manajemen Perangkat" }));
  await user.click(screen.getByRole("button", { name: "Perangkat Aktif" }));
  expect(await screen.findByRole("button", { name: "Tangguhkan" })).toBeEnabled();
  expect(screen.queryByRole("button", { name: "Cabut akses" })).not.toBeInTheDocument();
});

it("requests passkey verification before showing recovery actions on a stale session", async () => {
  const user = userEvent.setup();
  const passkeys = await import("@/lib/auth/passkeys");
  let verified = false;
  const verify = vi.spyOn(passkeys, "stepUp").mockImplementation(async () => { verified = true; });
  vi.mocked(api.get).mockImplementation(async path => path === "/admin/devices"
    ? { fresh_mfa: verified, items: [{ id: "candidate", name: "Uji", state: "pending", kind: "recovery",
      independent: true, date: "2026-10-01T00:00:00Z" }], next_cursor: null }
    : pagedUsers);
  try {
    renderPage();
    await user.click(screen.getByRole("button", { name: "Manajemen Perangkat" }));
    const step = await screen.findByRole("button", { name: "Verifikasi dengan kunci akses" });
    expect(screen.queryByRole("button", { name: "Setujui" })).not.toBeInTheDocument();
    await user.click(step);
    expect(await screen.findByRole("button", { name: "Setujui" })).toBeEnabled();
    expect(verify).toHaveBeenCalledOnce();
  } finally {
    verify.mockRestore();
  }
});

it("shows APK risk and distinguishes observation from a blocked request", async () => {
  const user = userEvent.setup();
  const event = { name: "Personel uji", organization: "Unit A", date: "2026-10-01T00:00:00Z", operation: "login" };
  vi.mocked(api.get).mockImplementation(async (path, options) => path === "/admin/devices"
    ? { items: options?.params?.view === "apk" ? [
      { ...event, id: "review", state: "review", blocked: false, reasons: ["root_indicators"] },
      { ...event, id: "denied", state: "high", blocked: true, reasons: ["attested_signer_mismatch"] },
    ] : [], next_cursor: null } : pagedUsers);
  renderPage();
  await user.click(screen.getByRole("button", { name: "Manajemen Perangkat" }));
  await user.click(screen.getByRole("button", { name: "Keamanan APK" }));
  expect(await screen.findByText(/Perlu ditinjau.*Indikasi root/)).toBeVisible();
  expect(screen.getByText(/Risiko tinggi.*Diblokir.*Sertifikat aplikasi berbeda/)).toBeVisible();
  expect(screen.queryByRole("button", { name: "Cabut akses" })).not.toBeInTheDocument();
});
