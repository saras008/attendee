import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api, ApiError } from "@/lib/api/client";
import type { PermissionsPayload, Shift, ShiftDetail } from "@/lib/api/types";

import ShiftTemplatesPage from "./page";

const toast = vi.hoisted(() => vi.fn());
const routerReplace = vi.fn();
const routerPush = vi.fn();

const navigation = vi.hoisted(() => {
  let query = "";
  const listeners = new Set<() => void>();
  return {
    getQuery: () => query,
    setQuery: (next: string) => {
      query = next;
      listeners.forEach((listener) => listener());
    },
    subscribe: (listener: () => void) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
});

const sessionState = vi.hoisted(() => ({
  organization_id: "org-1",
  organization_ids: ["org-1"] as string[],
  roles: ["hr_admin"] as string[],
  is_super_admin: false,
}));

const apiGet = vi.mocked(api.get);
const apiPost = vi.mocked(api.post);
const apiPatch = vi.mocked(api.patch);

vi.mock("@/components/ui/toast", () => ({ useToast: () => ({ toast }) }));
vi.mock("@/lib/api/client", () => {
  class MockApiError extends Error {
    constructor(message: string, readonly status = 400) {
      super(message);
      this.name = "ApiError";
    }
  }
  return {
    api: { get: vi.fn(), post: vi.fn(), patch: vi.fn() },
    ApiError: MockApiError,
  };
});
vi.mock("next/navigation", async () => {
  const { useSyncExternalStore } = await import("react");
  return {
    useSearchParams: () =>
      new URLSearchParams(
        useSyncExternalStore(navigation.subscribe, navigation.getQuery, navigation.getQuery),
      ),
    usePathname: () => "/shift-templates",
    useRouter: () => ({
      replace: (...args: unknown[]) => routerReplace(...args),
      push: (...args: unknown[]) => routerPush(...args),
    }),
  };
});
vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({
    session: {
      user: { id: "u1", full_name: "HR" },
      permissions: {
        organization_id: sessionState.organization_id,
        organization_ids: sessionState.organization_ids,
        roles: sessionState.roles,
        is_super_admin: sessionState.is_super_admin,
      } as unknown as PermissionsPayload,
    },
    can: () => true,
  }),
}));

const orgItems = [
  { id: "org-1", name: "Primary Org", code: "PRIMARY", status: "active" },
  { id: "org-2", name: "Other Org", code: "OTHER", status: "active" },
];

const baseShift: Shift = {
  id: "shift-1",
  office_id: "site-1",
  organization_id: "org-1",
  name: "Template Pagi",
  code: "PAGI",
  start_time: "07:00:00",
  end_time: "15:00:00",
  crosses_midnight: false,
  break_duration_minutes: 60,
  inherit_grace: true,
  grace_period_minutes: 0,
  status: "active",
  assigned_employee_count: 7,
  created_at: "2026-12-08T00:00:00Z",
  updated_at: "2026-12-08T00:00:00Z",
};

function setupGet(options: {
  sites?: { id: string; name: string; status: string }[];
  shifts?: Shift[];
  list?: Record<string, unknown>;
  detail?: ShiftDetail;
  orgs?: typeof orgItems;
} = {}) {
  const shifts = options.shifts ?? [baseShift];
  const list = options.list ?? {
    items: shifts,
    total: shifts.length,
    page: 1,
    page_size: 10,
    pages: 1,
  };
  const detail = options.detail ?? { ...baseShift, references: [] };
  const orgs = options.orgs ?? orgItems;
  apiGet.mockImplementation(async (path: string) => {
    if (path === "organizations") {
      return { items: orgs, total: orgs.length, page: 1, page_size: 100, pages: 1 };
    }
    if (path === "admin/shifts/review") return [];
    if (path === "admin/shifts/sites") return options.sites ?? [{ id: "site-1", name: "Site", status: "active" }];
    if (path === "admin/shifts") return list;
    if (path.startsWith("admin/shifts/")) return detail;
    throw new Error(`unexpected GET ${path}`);
  });
}

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ShiftTemplatesPage />
    </QueryClientProvider>,
  );
}

async function findTable() {
  return screen.findByRole("table");
}

describe("ShiftTemplatesPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    navigation.setQuery("");
    sessionState.organization_id = "org-1";
    sessionState.organization_ids = ["org-1"];
    sessionState.roles = ["hr_admin"];
    sessionState.is_super_admin = false;
    setupGet();
    apiPost.mockResolvedValue(baseShift);
    apiPatch.mockResolvedValue(baseShift);
  });

  it("previews site copies before writing and shows skipped conflicts", async () => {
    setupGet({ sites: [
      { id: "site-1", name: "Jakarta", status: "active" },
      { id: "site-2", name: "Bandung", status: "active" },
      { id: "site-3", name: "Solo", status: "active" },
    ] });
    apiPost.mockResolvedValue([
      { office_id: "site-2", code: "PAGI", source_id: "shift-1", reason: null },
      { office_id: "site-3", code: "PAGI", source_id: "shift-1", reason: "Kode sudah digunakan" },
    ]);
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Salin dari Lokasi Lain" }));
    const dialog = within(await screen.findByRole("dialog"));
    await user.selectOptions(dialog.getByLabelText(/Lokasi sumber/), "site-1");
    for (const name of [/PAGI/, /Bandung/, /Solo/]) {
      await user.click(await dialog.findByRole("checkbox", { name }));
    }
    await user.click(dialog.getByText("Tinjau Salinan"));
    expect(await dialog.findByText(/1 akan dibuat, 1 dilewati/)).toBeInTheDocument();
    expect(apiPost).toHaveBeenCalledWith("admin/shifts/copy", {
      source_office_id: "site-1", shift_ids: ["shift-1"], office_ids: ["site-2", "site-3"], preview: true,
    });
    await user.click(dialog.getByText("Konfirmasi Salin"));
    expect(await dialog.findByText(/1 berhasil dibuat, 1 dilewati/)).toBeInTheDocument();
    expect(apiPost).toHaveBeenLastCalledWith("admin/shifts/copy", expect.objectContaining({ preview: false }));
  });

  it("loads template shifts into a desktop table with server-side defaults and no WIB or employee count", async () => {
    renderPage();

    const table = await findTable();
    const row = within(table).getByText("PAGI").closest("tr");
    expect(row).not.toBeNull();
    const cells = within(row as HTMLElement);
    expect(cells.getByText("Template Pagi")).toBeInTheDocument();
    expect(cells.getByText("07:00 – 15:00")).toBeInTheDocument();
    expect(cells.getByText("7 jam")).toBeInTheDocument();
    expect(cells.getByText("60 menit")).toBeInTheDocument();
    expect(cells.getByText("Ikuti kebijakan")).toBeInTheDocument();
    expect(cells.getByText("Aktif")).toBeInTheDocument();
    expect(screen.queryByText(/Karyawan/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/WIB/)).not.toBeInTheDocument();
    expect(screen.queryByText(/7 orang/)).not.toBeInTheDocument();
    expect(screen.getByText("Primary Org")).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Pilih organisasi" })).not.toBeInTheDocument();

    expect(apiGet).toHaveBeenCalledWith(
      "admin/shifts",
      expect.objectContaining({
        params: expect.objectContaining({
          page: 1,
          page_size: 10,
          organization_id: "org-1",
          status: "active,inactive",
          sort_by: "code",
          sort_dir: "asc",
        }),
      }),
    );
  });

  it("shows a midnight indicator on mobile cards and supports a custom grace display", async () => {
    const nightShift: Shift = {
      ...baseShift,
      id: "shift-night",
      code: "MALAM",
      name: "Template Malam",
      start_time: "22:00:00",
      end_time: "06:00:00",
      crosses_midnight: true,
      inherit_grace: false,
      grace_period_minutes: 20,
    };
    setupGet({ shifts: [nightShift], detail: { ...nightShift, references: [] } });
    renderPage();

    const mobile = await screen.findByRole("region", { name: "Daftar template shift seluler" });
    expect(within(mobile).getByText("Template Malam")).toBeInTheDocument();
    expect(within(mobile).getByText("Melewati tengah malam")).toBeInTheDocument();
    expect(within(mobile).getByText("20 menit")).toBeInTheDocument();
    expect(within(mobile).queryByText(/Karyawan/i)).not.toBeInTheDocument();
  });

  it("filters, sorts, changes page size, and paginates through the API", async () => {
    const user = userEvent.setup();
    setupGet({
      list: { items: [baseShift], total: 15, page: 1, page_size: 10, pages: 2 },
    });
    renderPage();
    await findTable();

    await user.type(screen.getByRole("searchbox", { name: "Cari template" }), "pagi");
    await waitFor(() =>
      expect(apiGet).toHaveBeenLastCalledWith(
        "admin/shifts",
        expect.objectContaining({
          params: expect.objectContaining({ search: "pagi", page: 1 }),
        }),
      ),
    );

    await user.selectOptions(screen.getByLabelText("Filter status"), "archived");
    await waitFor(() =>
      expect(apiGet).toHaveBeenLastCalledWith(
        "admin/shifts",
        expect.objectContaining({
          params: expect.objectContaining({ status: "archived", page: 1 }),
        }),
      ),
    );

    await user.selectOptions(screen.getByLabelText("Baris per halaman"), "25");
    await waitFor(() =>
      expect(apiGet).toHaveBeenLastCalledWith(
        "admin/shifts",
        expect.objectContaining({
          params: expect.objectContaining({ page_size: 25, page: 1 }),
        }),
      ),
    );

    await user.click(screen.getByRole("button", { name: "Urutkan berdasarkan Nama" }));
    await waitFor(() =>
      expect(apiGet).toHaveBeenLastCalledWith(
        "admin/shifts",
        expect.objectContaining({
          params: expect.objectContaining({ sort_by: "name", sort_dir: "asc" }),
        }),
      ),
    );

    await user.click(screen.getByRole("button", { name: "Berikutnya" }));
    await waitFor(() =>
      expect(apiGet).toHaveBeenLastCalledWith(
        "admin/shifts",
        expect.objectContaining({
          params: expect.objectContaining({ page: 2 }),
        }),
      ),
    );
  });

  it("shows an organization selector for multiple organizations and persists the selection in the query", async () => {
    const user = userEvent.setup();
    sessionState.organization_ids = ["org-1", "org-2"];
    renderPage();
    await findTable();

    const select = await screen.findByRole("combobox", { name: "Pilih organisasi" });
    expect(select).toHaveValue("org-1");
    await waitFor(() =>
      expect(within(select).getByRole("option", { name: "Other Org" })).toBeInTheDocument(),
    );
    await user.selectOptions(select, "org-2");

    expect(routerReplace).toHaveBeenCalledWith(
      "/shift-templates?organization_id=org-2",
      { scroll: false },
    );
    await waitFor(() =>
      expect(apiGet).toHaveBeenLastCalledWith(
        "admin/shifts",
        expect.objectContaining({
          params: expect.objectContaining({ organization_id: "org-2" }),
        }),
      ),
    );
  });

  it("creates a template in the selected organization with inherited grace by default", async () => {
    const user = userEvent.setup();
    renderPage();
    await findTable();

    await user.click(screen.getByRole("button", { name: "Buat Template" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Buat Template Shift")).toBeInTheDocument();
    expect(within(dialog).queryByLabelText("Toleransi khusus (menit)")).not.toBeInTheDocument();

    await user.type(within(dialog).getByLabelText(/^Kode/), "s");
    expect(within(dialog).getByLabelText(/^Kode/)).toHaveValue("S");
    await user.type(within(dialog).getByLabelText(/^Nama template/), "Template Siang");
    await user.click(within(dialog).getByRole("button", { name: "Simpan Template" }));

    await waitFor(() =>
      expect(apiPost).toHaveBeenCalledWith(
        "admin/shifts",
        {
          office_id: "site-1",
          code: "S",
          name: "Template Siang",
          start_time: "07:00",
          end_time: "15:00",
          crosses_midnight: false,
          break_duration_minutes: 60,
          inherit_grace: true,
          grace_period_minutes: 0,
          status: "active",
        },
        { params: { organization_id: "org-1" } },
      ),
    );
    expect(toast).toHaveBeenCalledWith(expect.objectContaining({ variant: "success" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("shows inline validation errors near fields and blocks invalid submissions", async () => {
    const user = userEvent.setup();
    renderPage();
    await findTable();

    await user.click(screen.getByRole("button", { name: "Buat Template" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText(/^Kode/), "bad code");
    const breakInput = within(dialog).getByLabelText("Istirahat (menit)");
    await user.clear(breakInput);
    await user.type(breakInput, "480");
    await user.click(within(dialog).getByRole("radio", { name: "Toleransi khusus" }));
    const graceInput = within(dialog).getByLabelText("Toleransi khusus (menit)");
    await user.clear(graceInput);
    await user.type(graceInput, "481");
    await user.click(within(dialog).getByRole("button", { name: "Simpan Template" }));

    expect(within(dialog).getByText("Nama template wajib diisi.")).toBeInTheDocument();
    expect(
      within(dialog).getByText(/Gunakan hanya huruf A-Z, angka, tanda hubung/),
    ).toBeInTheDocument();
    expect(
      within(dialog).getByText(/Istirahat harus lebih singkat dari durasi shift/),
    ).toBeInTheDocument();
    expect(
      within(dialog).getByText(/Toleransi tidak boleh melebihi durasi shift/),
    ).toBeInTheDocument();
    expect(apiPost).not.toHaveBeenCalled();
  });

  it("treats equal start and end times as a 24 hour shift", async () => {
    const user = userEvent.setup();
    renderPage();
    await findTable();

    await user.click(screen.getByRole("button", { name: "Buat Template" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText(/^Kode/), "full24");
    await user.type(within(dialog).getByLabelText(/^Nama template/), "Shift 24 Jam");
    const start = within(dialog).getByLabelText("Jam mulai");
    const end = within(dialog).getByLabelText("Jam selesai");
    await user.clear(start);
    await user.type(start, "07:00");
    await user.clear(end);
    await user.type(end, "07:00");

    expect(within(dialog).getByText(/Shift 24 jam/)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Simpan Template" }));

    await waitFor(() =>
      expect(apiPost).toHaveBeenCalledWith(
        "admin/shifts",
        expect.objectContaining({
          code: "FULL24",
          crosses_midnight: true,
          start_time: "07:00",
          end_time: "07:00",
        }),
        { params: { organization_id: "org-1" } },
      ),
    );
  });

  it("edits an unreferenced template in a side panel", async () => {
    const user = userEvent.setup();
    renderPage();
    const table = await findTable();

    await user.click(within(table).getByRole("button", { name: "Ubah" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Ubah Template Shift")).toBeInTheDocument();

    const nameInput = within(dialog).getByLabelText(/^Nama template/);
    await user.clear(nameInput);
    await user.type(nameInput, "Template Pagi Baru");
    await user.click(within(dialog).getByRole("button", { name: "Simpan Template" }));

    await waitFor(() =>
      expect(apiPatch).toHaveBeenCalledWith(
        "admin/shifts/shift-1",
        expect.objectContaining({
          code: "PAGI",
          name: "Template Pagi Baru",
          start_time: "07:00",
          end_time: "15:00",
          crosses_midnight: false,
          break_duration_minutes: 60,
          inherit_grace: true,
          grace_period_minutes: 0,
          status: "active",
        }),
      ),
    );
  });

  it("locks referenced template fields and only sends name and status", async () => {
    const user = userEvent.setup();
    setupGet({
      detail: {
        ...baseShift,
        references: [
          { type: "schedule", count: 2 },
          { type: "attendance", count: 1 },
        ],
      },
    });
    renderPage();
    const table = await findTable();

    await user.click(within(table).getByRole("button", { name: "Ubah" }));
    const dialog = await screen.findByRole("dialog");
    expect(
      await within(dialog).findByText("Template sudah dipakai data operasional"),
    ).toBeInTheDocument();
    expect(
      within(dialog).getByText(/Jadwal\/matrix shift \(2\), Catatan absensi \(1\)/),
    ).toBeInTheDocument();

    expect(within(dialog).getByLabelText(/^Kode/)).toBeDisabled();
    expect(within(dialog).getByLabelText("Jam mulai")).toBeDisabled();
    expect(within(dialog).getByLabelText("Jam selesai")).toBeDisabled();
    expect(within(dialog).getByLabelText("Istirahat (menit)")).toBeDisabled();
    expect(within(dialog).getByRole("radio", { name: "Ikuti kebijakan absensi" })).toBeDisabled();
    expect(within(dialog).getByLabelText("Status")).toBeEnabled();
    const nameInput = within(dialog).getByLabelText(/^Nama template/);
    expect(nameInput).toBeEnabled();

    await user.clear(nameInput);
    await user.type(nameInput, "Nama Baru");
    await user.click(within(dialog).getByRole("button", { name: "Simpan Template" }));

    await waitFor(() =>
      expect(apiPatch).toHaveBeenCalledWith("admin/shifts/shift-1", {
        name: "Nama Baru",
        status: "active",
      }),
    );
  });

  it("duplicates a template into a create dialog with code cleared and status active", async () => {
    const user = userEvent.setup();
    const nightShift: Shift = {
      ...baseShift,
      id: "shift-night",
      code: "MALAM",
      name: "Template Malam",
      start_time: "22:00:00",
      end_time: "06:00:00",
      crosses_midnight: true,
      break_duration_minutes: 45,
      inherit_grace: false,
      grace_period_minutes: 20,
      status: "inactive",
    };
    setupGet({ shifts: [nightShift], detail: { ...nightShift, references: [] } });
    renderPage();
    const table = await findTable();

    await user.click(within(table).getByRole("button", { name: "Duplikat" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Duplikat Template Shift")).toBeInTheDocument();
    expect(within(dialog).getByLabelText(/^Kode/)).toHaveValue("");
    expect(within(dialog).getByLabelText(/^Nama template/)).toHaveValue("Template Malam");
    expect(within(dialog).getByLabelText("Jam mulai")).toHaveValue("22:00");
    expect(within(dialog).getByLabelText("Jam selesai")).toHaveValue("06:00");
    expect(within(dialog).getByLabelText("Istirahat (menit)")).toHaveValue(45);
    expect(within(dialog).getByRole("radio", { name: "Toleransi khusus" })).toBeChecked();
    expect(within(dialog).getByLabelText("Toleransi khusus (menit)")).toHaveValue(20);
    expect(within(dialog).getByLabelText("Status")).toBeDisabled();
    expect(within(dialog).getByLabelText("Status")).toHaveValue("active");

    await user.type(within(dialog).getByLabelText(/^Kode/), "m2");
    await user.click(within(dialog).getByRole("button", { name: "Simpan Template" }));

    await waitFor(() =>
      expect(apiPost).toHaveBeenCalledWith(
        "admin/shifts",
        {
          office_id: "site-1",
          code: "M2",
          name: "Template Malam",
          start_time: "22:00",
          end_time: "06:00",
          crosses_midnight: true,
          break_duration_minutes: 45,
          inherit_grace: false,
          grace_period_minutes: 20,
          status: "active",
        },
        { params: { organization_id: "org-1" } },
      ),
    );
  });

  it("confirms archiving with history preserved and hides archive for archived rows", async () => {
    const user = userEvent.setup();
    renderPage();
    let table = await findTable();

    await user.click(within(table).getByRole("button", { name: "Arsipkan" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Arsipkan template shift?")).toBeInTheDocument();
    expect(within(dialog).getByText(/Riwayat dan data operasional/)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Arsipkan" }));

    await waitFor(() =>
      expect(apiPatch).toHaveBeenCalledWith("admin/shifts/shift-1", { status: "archived" }),
    );

    setupGet({
      shifts: [{ ...baseShift, status: "archived" }],
      detail: { ...baseShift, status: "archived", references: [] },
    });
    cleanup();
    renderPage();
    table = await findTable();
    const row = within(table).getByText("PAGI").closest("tr") as HTMLElement;
    expect(within(row).queryByRole("button", { name: "Arsipkan" })).not.toBeInTheDocument();
    expect(within(row).getByRole("button", { name: "Duplikat" })).toBeInTheDocument();
  });

  it("confirms before closing a dirty dialog", async () => {
    const user = userEvent.setup();
    renderPage();
    await findTable();

    await user.click(screen.getByRole("button", { name: "Buat Template" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText(/^Nama template/), "Belum disimpan");
    await user.click(within(dialog).getByRole("button", { name: "Batal" }));

    const confirmDialog = (await screen.findByText("Buang perubahan?")).closest(
      '[role="dialog"]',
    ) as HTMLElement;
    await user.click(
      within(confirmDialog).getByRole("button", { name: "Buang perubahan" }),
    );
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(apiPost).not.toHaveBeenCalled();
  });

  it("renders read-only roles without write controls or an action column", async () => {
    sessionState.roles = ["supervisor"];
    renderPage();
    const table = await findTable();

    expect(screen.queryByRole("button", { name: "Buat Template" })).not.toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Aksi" })).not.toBeInTheDocument();
    expect(within(table).queryByRole("button", { name: "Ubah" })).not.toBeInTheDocument();
    expect(within(table).queryByRole("button", { name: "Duplikat" })).not.toBeInTheDocument();
    expect(within(table).queryByRole("button", { name: "Arsipkan" })).not.toBeInTheDocument();
    expect(screen.getByLabelText("Filter status")).toBeInTheDocument();
  });

  it("denies roles outside the template shift readers", async () => {
    sessionState.roles = ["employee"];
    renderPage();

    expect(await screen.findByText("Akses tidak tersedia")).toBeInTheDocument();
    expect(apiGet).not.toHaveBeenCalledWith("admin/shifts", expect.anything());
  });

  it("shows an empty state with a create action when no templates exist", async () => {
    setupGet({ shifts: [], list: { items: [], total: 0, page: 1, page_size: 10, pages: 0 } });
    renderPage();

    expect(await screen.findByText("Belum ada template shift")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Buat Template" }).length).toBeGreaterThan(0);
  });

  it("maps duplicate code and referenced template errors to Indonesian messages", async () => {
    const user = userEvent.setup();
    apiPost.mockRejectedValue(new ApiError("Shift code already exists in this organization", 409));
    renderPage();
    await findTable();

    await user.click(screen.getByRole("button", { name: "Buat Template" }));
    let dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText(/^Kode/), "dup");
    await user.type(within(dialog).getByLabelText(/^Nama template/), "Duplikat");
    await user.click(within(dialog).getByRole("button", { name: "Simpan Template" }));
    expect(
      await within(dialog).findByText("Kode template sudah digunakan di lokasi ini."),
    ).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Batal" }));
    const confirmDialog = (await screen.findByText("Buang perubahan?")).closest(
      '[role="dialog"]',
    ) as HTMLElement;
    await user.click(
      within(confirmDialog).getByRole("button", { name: "Buang perubahan" }),
    );

    apiPatch.mockRejectedValue(
      new ApiError(
        "Shift template is referenced by operational data; only name and status may change",
        409,
      ),
    );
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    await user.click(within(await findTable()).getByRole("button", { name: "Ubah" }));
    dialog = await screen.findByRole("dialog");
    const nameInput = await within(dialog).findByLabelText(/^Nama template/);
    await waitFor(() => expect(nameInput).toBeEnabled());
    await user.clear(nameInput);
    await user.type(nameInput, "Baru");
    await user.click(within(dialog).getByRole("button", { name: "Simpan Template" }));
    expect(
      await within(dialog).findByText(
        "Template shift sudah dipakai data operasional. Hanya nama dan status yang dapat diubah.",
      ),
    ).toBeInTheDocument();
  });

  it("maps forbidden list errors and offers a retry action", async () => {
    const user = userEvent.setup();
    apiGet.mockImplementation(async (path: string) => {
      if (path === "organizations") {
        return { items: orgItems, total: 2, page: 1, page_size: 100, pages: 1 };
      }
      throw new ApiError("Organization management permission required", 403);
    });
    renderPage();

    expect(await screen.findByText("Template shift gagal dimuat")).toBeInTheDocument();
    expect(
      screen.getByText("Anda tidak memiliki hak untuk melakukan tindakan ini."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Coba lagi" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Coba lagi" }));
  });
});
