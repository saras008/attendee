import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "@/lib/api/client";

import SiteClientPage from "./page";

const sessionState = vi.hoisted(() => ({ roles: ["super_admin"] as string[] }));

vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({ session: { permissions: { roles: sessionState.roles } } }),
}));
vi.mock("@/components/ui/toast", () => ({ useToast: () => ({ toast: vi.fn() }) }));
vi.mock("@/lib/api/client", () => ({
  api: { get: vi.fn(), post: vi.fn(), patch: vi.fn() },
  ApiError: class extends Error {},
}));

const siteRow = {
  id: "office-1",
  code: "JKT-HO",
  site_name: "Jakarta Head Office",
  region: "Jakarta",
  address: "Jl. Sudirman",
  latitude: -6.2,
  longitude: 106.8,
  geofence_radius: 100,
  status: "active",
  client_company_id: "client-1",
  client_name: "PT Nusantara Properti",
  client_count: 1,
  service_line: "security",
  contract_status: "perpanjangan",
  contract_end_date: "2026-06-01",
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
      <SiteClientPage />
    </QueryClientProvider>,
  );
}

describe("Site & Client page", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    sessionState.roles = ["super_admin"];
    vi.mocked(api.get).mockImplementation(async (path: string) => {
      if (path === "site-clients") return listResponse;
      return { items: [], total: 0, page: 1, page_size: 100, pages: 0 };
    });
  });

  it("renders live KPIs and the site directory from the API", async () => {
    renderPage();

    expect(await screen.findByRole("row", { name: /Jakarta Head Office/ })).toBeInTheDocument();
    expect(screen.getByText("Total Client Aktif").parentElement).toHaveTextContent("3");
    expect(screen.getByText("92% hadir hari ini")).toBeInTheDocument();
    expect(screen.queryByText(/prototipe/i)).not.toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith("site-clients", { params: { page: 1, page_size: 10 } });
  });

  it("hides management actions from read-only roles", async () => {
    sessionState.roles = ["auditor"];
    renderPage();

    await screen.findByRole("row", { name: /Jakarta Head Office/ });
    expect(screen.queryByRole("button", { name: /Tambah Site/ })).not.toBeInTheDocument();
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

  it("creates a site with its client and contract in one request", async () => {
    const user = userEvent.setup();
    vi.mocked(api.post).mockResolvedValue(siteRow);
    renderPage();
    await screen.findByRole("row", { name: /Jakarta Head Office/ });

    await user.click(screen.getByRole("button", { name: /Tambah Site \/ Client/ }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Nama Site"), "Menara Thamrin");
    await user.type(within(dialog).getByLabelText("Nama Perusahaan Client"), "PT Thamrin Jaya");
    await user.type(within(dialog).getByLabelText("Latitude"), "-6.19");
    await user.type(within(dialog).getByLabelText("Longitude"), "106.82");
    await user.type(within(dialog).getByLabelText("Mulai Kontrak"), "2026-01-01");
    await user.click(within(dialog).getByRole("button", { name: "Simpan Site" }));

    await waitFor(() =>
      expect(api.post).toHaveBeenCalledWith(
        "site-clients",
        expect.objectContaining({
          site_name: "Menara Thamrin",
          client_name: "PT Thamrin Jaya",
          latitude: -6.19,
          longitude: 106.82,
          geofence_radius: 100,
          service_line: "security",
          contract_start_date: "2026-01-01",
          contract_end_date: null,
        }),
      ),
    );
  });
});
