import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "@/lib/api/client";

import SchedulesPage from "./page";

const toast = vi.hoisted(() => vi.fn());

vi.mock("@/components/ui/toast", () => ({ useToast: () => ({ toast }) }));
vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({
    session: { permissions: { roles: ["hr_admin"] } },
  }),
}));
vi.mock("@/lib/api/client", () => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn() },
  ApiError: class extends Error {},
}));

function currentMonday(): string {
  const today = new Date();
  today.setDate(today.getDate() - ((today.getDay() + 6) % 7));
  return `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
}

const monday = currentMonday();

function matrixResponse(page: number) {
  return {
    office_id: "office-1",
    office_name: "Kantor Pusat",
    week_start: monday,
    week_end: monday,
    status: "draft",
    published_at: null,
    updated_at: "2026-12-07T00:00:00Z",
    shifts: [
      {
        id: "shift-pagi",
        name: "Pagi",
        code: "P",
        start_time: "07:00:00",
        end_time: "15:00:00",
        crosses_midnight: false,
        break_duration_minutes: 60,
        paid_minutes: 420,
        active: true,
      },
    ],
    rows: [
      {
        employee_id: "emp-1",
        employee_number: "EMP-001",
        full_name: "Budi Santoso",
        position_name: "Satpam",
        cells: { [monday]: "shift-pagi" },
        leave_dates: [],
        warnings: {},
        total_minutes: 420,
      },
    ],
    kpi: { total_employees: 1, total_minutes: 420, attendance_rate: null, scheduled_past: 0, attended_past: 0, incomplete_employees: 0, review_employees: 0 },
    affected_employees: 1,
    coverage_warnings: [],
    total: 25,
    page,
    page_size: 10,
    pages: 3,
  };
}

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <SchedulesPage />
    </QueryClientProvider>,
  );
}

describe("SchedulesPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.get).mockImplementation(async (path: string, options?: { params?: Record<string, unknown> }) => {
      if (path === "shift-matrix/offices") return [{ id: "office-1", name: "Kantor Pusat" }];
      if (path === "shift-matrix") return matrixResponse(Number(options?.params?.page ?? 1));
      throw new Error(`unexpected GET ${path}`);
    });
  });

  it("loads the matrix from the API instead of the static prototype", async () => {
    renderPage();

    expect(await screen.findByText("Budi Santoso")).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith(
      "shift-matrix",
      expect.objectContaining({
        params: expect.objectContaining({ office_id: "office-1", page: 1, page_size: 10 }),
      }),
    );
    expect(screen.queryByText(/Prototipe/)).not.toBeInTheDocument();
  });

  it("requests the next page when a page button is clicked", async () => {
    const user = userEvent.setup();
    renderPage();

    await screen.findByText("Budi Santoso");
    await user.click(screen.getByRole("button", { name: "Halaman berikutnya" }));

    await waitFor(() =>
      expect(api.get).toHaveBeenCalledWith(
        "shift-matrix",
        expect.objectContaining({ params: expect.objectContaining({ page: 2 }) }),
      ),
    );
  });

  it("cycles a cell from its shift to OFF through the cell endpoint", async () => {
    const user = userEvent.setup();
    vi.mocked(api.put).mockResolvedValue({});
    renderPage();

    await user.click(
      (await screen.findAllByRole("button", { name: /^Budi Santoso,/ }))[0],
    );
    await user.selectOptions(screen.getByRole("combobox", { name: "Shift atau libur" }), "off");
    await user.click(screen.getByRole("button", { name: "Simpan ke draf" }));

    await waitFor(() =>
      expect(api.put).toHaveBeenCalledWith("shift-matrix/cell", {
        office_id: "office-1",
        employee_id: "emp-1",
        work_date: monday,
        shift_id: null,
      }),
    );
  });

  it("publishes the week through the publish endpoint", async () => {
    const user = userEvent.setup();
    vi.mocked(api.post).mockResolvedValue({ status: "published", published_at: "2026-06-01T00:00:00Z" });
    renderPage();

    await user.click(await screen.findByRole("button", { name: /Periksa dan terbitkan/ }));
    await user.click(screen.getByRole("button", { name: "Terbitkan jadwal" }));

    await waitFor(() =>
      expect(api.post).toHaveBeenCalledWith(
        "shift-matrix/publish",
        expect.objectContaining({
          office_id: "office-1",
          week_start: expect.any(String),
        }),
      ),
    );
    expect(toast).toHaveBeenCalledWith(expect.objectContaining({ variant: "success" }));
  });

  it("filters the matrix by service line through the API", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Budi Santoso");

    await user.selectOptions(screen.getByRole("combobox", { name: "Jenis jasa" }), "cleaning");

    await waitFor(() =>
      expect(api.get).toHaveBeenCalledWith(
        "shift-matrix",
        expect.objectContaining({ params: expect.objectContaining({ service_line: "cleaning" }) }),
      ),
    );
  });

  it("disables cells and links to shift creation when the office has no active shift", async () => {
    vi.mocked(api.get).mockImplementation(async (path: string) => {
      if (path === "shift-matrix/offices") return [{ id: "office-1", name: "Kantor Pusat" }];
      if (path === "shift-matrix") return { ...matrixResponse(1), shifts: [] };
      throw new Error(`unexpected GET ${path}`);
    });

    renderPage();

    expect(await screen.findByText(/Belum ada template aktif/)).toBeInTheDocument();
    const link = screen.getByRole("link", { name: "Buka template shift" });
    expect(link).toHaveAttribute("href", "/shift-templates");
    expect(screen.getAllByRole("button", { name: /^Budi Santoso,/ }).length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: /Isi otomatis/ })).toBeDisabled();
  });
});
