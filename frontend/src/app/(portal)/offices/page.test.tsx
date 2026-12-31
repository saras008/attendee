import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "@/lib/api/client";

import OfficesPage from "./page";

const sessionState = vi.hoisted(() => ({ roles: ["super_admin"] as string[] }));

vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({
    session: { permissions: { roles: sessionState.roles } },
    can: () => false,
  }),
}));
vi.mock("@/components/shared/map-preview", () => ({ MapPreviewAction: () => null }));
vi.mock("@/components/ui/toast", () => ({ useToast: () => ({ toast: vi.fn() }) }));
vi.mock("@/lib/api/client", () => ({
  api: { get: vi.fn(), post: vi.fn(), patch: vi.fn() },
  ApiError: class extends Error {},
}));

const siteRow = {
  version: "original",
  id: "office-1",
  code: "JKT-HO",
  site_name: "Jakarta Head Office",
  region: "Jakarta",
  address: "Jl. Sudirman",
  latitude: -6.2,
  longitude: 106.8,
  geofence_radius: 100,
  geofence_override_enabled: false,
  timezone: "Asia/Jakarta",
  weekly_scheduled_minutes_limit: 2400,
  status: "active",
  client_company_id: "client-1",
  client_name: "PT Nusantara Properti",
  client_count: 1,
  service_line: "security",
  service_lines: ["security"],
  contract_status: "perpanjangan",
  contract_reference: "KTR-001",
  contract_start_date: "2026-01-01",
  contract_end_date: "2026-06-01",
  contract_active: true,
  pic_employee_id: null,
  pic_name: "Sari Dewi",
  personnel_count: 12,
  present_today: 11,
  attendance_rate: 92,
};

const listResponse = {
  kpis: {
    active_client_count: 3,
    site_count: 1,
    personnel_count: 12,
    attendance_rate: 92,
    expiring_contract_count: 1,
  },
  regions: ["Jakarta"],
  items: [siteRow],
  total: 1,
  page: 1,
  page_size: 10,
  pages: 1,
};

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <OfficesPage />
    </QueryClientProvider>,
  );
}

describe("Lokasi operasional page", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    sessionState.roles = ["super_admin"];
    vi.mocked(api.get).mockImplementation(async (path: string) => {
      if (path === "site-clients") return listResponse;
      return { items: [], total: 0, page: 1, page_size: 100, pages: 0 };
    });
  });

  it("keeps server sorting and page size together, and distinguishes filtered results", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole("row", {name: /Jakarta Head Office/});
    await user.selectOptions(screen.getByLabelText("Baris"), "50");
    await user.selectOptions(screen.getByLabelText("Urutkan"), "-site_name");
    await waitFor(() => expect(api.get).toHaveBeenCalledWith("site-clients", {params:{page:1,page_size:50,sort:"-site_name"}}));
    vi.mocked(api.get).mockResolvedValue({...listResponse,items:[],total:0,pages:0});
    await user.selectOptions(screen.getByLabelText("Filter status kontrak"), "aktif");
    expect(await screen.findByText("Tidak ada lokasi atau klien yang cocok")).toBeInTheDocument();
    expect(screen.queryByText("Belum ada lokasi operasional")).not.toBeInTheDocument();
  });

  it("renders live KPIs and the location directory from the API", async () => {
    renderPage();

    expect(await screen.findByRole("row", { name: /Jakarta Head Office/ })).toBeInTheDocument();
    expect(screen.getByText("Total Klien Aktif").parentElement).toHaveTextContent("3");
    expect(screen.getByText("Total Lokasi Terkelola").parentElement).toHaveTextContent("1");
    expect(screen.getByText("92% hadir hari ini")).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Status Lokasi" })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Status Kontrak" })).toBeInTheDocument();
    expect(screen.queryByText(/prototipe/i)).not.toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith("site-clients", { params: { page: 1, page_size: 10 } });
  });

  it("hides management actions from read-only roles", async () => {
    sessionState.roles = ["auditor"];
    renderPage();

    await screen.findByRole("row", { name: /Jakarta Head Office/ });
    expect(screen.queryByRole("button", { name: /Tambah Lokasi/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Edit Jakarta Head Office/ })).not.toBeInTheDocument();
  });

  it("sends the contract status filter to the API", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole("row", { name: /Jakarta Head Office/ });

    await user.selectOptions(screen.getByLabelText("Filter status kontrak"), "perpanjangan");

    await waitFor(() =>
      expect(api.get).toHaveBeenLastCalledWith("site-clients", {
        params: { page: 1, page_size: 10, contract_status: "perpanjangan" },
      }),
    );
  });

  it("creates a location with its client, contract, and office settings in one request", async () => {
    const user = userEvent.setup();
    vi.mocked(api.post).mockResolvedValue(siteRow);
    renderPage();
    await screen.findByRole("row", { name: /Jakarta Head Office/ });

    await user.click(screen.getByRole("button", { name: /Tambah Lokasi \/ Klien/ }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Nama Lokasi"), "Menara Thamrin");
    await user.type(within(dialog).getByLabelText("Kode Lokasi"), "jkt-thm");
    await user.type(within(dialog).getByLabelText("Nama Perusahaan Klien"), "PT Thamrin Jaya");
    await user.type(within(dialog).getByLabelText("Latitude"), "-6.19");
    await user.type(within(dialog).getByLabelText("Longitude"), "106.82");
    await user.selectOptions(within(dialog).getByLabelText("Zona Waktu"), "Asia/Makassar");
    await user.type(within(dialog).getByLabelText("Batas jadwal mingguan (menit)"), "2400");
    await user.click(within(dialog).getByLabelText("Izinkan override geofence"));
    await user.selectOptions(within(dialog).getByLabelText("Status Lokasi"), "inactive");
    await user.type(within(dialog).getByLabelText("Mulai Kontrak"), "2026-01-01");
    await user.click(within(dialog).getByRole("button", { name: "Simpan Lokasi" }));

    await waitFor(() =>
      expect(api.post).toHaveBeenCalledWith(
        "site-clients",
        expect.objectContaining({
          site_name: "Menara Thamrin",
          code: "JKT-THM",
          client_name: "PT Thamrin Jaya",
          latitude: -6.19,
          longitude: 106.82,
          geofence_radius: 100,
          geofence_override_enabled: true,
          timezone: "Asia/Makassar",
          weekly_scheduled_minutes_limit: 2400,
          status: "inactive",
          service_line: "security",
          contract_start_date: "2026-01-01",
          contract_end_date: null,
        }),
      ),
    );
  });

  it("updates location status independently from contract activation", async () => {
    const user = userEvent.setup();
    vi.mocked(api.patch).mockResolvedValue({ ...siteRow, status: "inactive" });
    renderPage();
    await screen.findByRole("row", { name: /Jakarta Head Office/ });

    await user.click(screen.getByRole("button", { name: /Edit Jakarta Head Office/ }));
    const dialog = await screen.findByRole("dialog");
    await user.selectOptions(within(dialog).getByLabelText("Status Lokasi"), "inactive");
    await user.click(within(dialog).getByRole("button", { name: "Simpan Lokasi" }));

    await waitFor(() =>
      expect(api.patch).toHaveBeenCalledWith(
        "site-clients/office-1",
        expect.objectContaining({ status: "inactive", expected_version: "original" }),
      ),
    );
    const payload = vi.mocked(api.patch).mock.calls[0][1] as Record<string, unknown>;
    expect(payload).not.toHaveProperty("contract_active");
  });
});
