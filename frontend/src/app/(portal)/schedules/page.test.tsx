import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { localDateIn, DEFAULT_TIMEZONE } from "@/lib/timezone";
import { api } from "@/lib/api/client";

import { addDays, monday as weekOf } from "./calendar-period";
import type { Cell } from "./use-calendar-edits";
import SchedulesPage from "./page";

const auth = vi.hoisted(() => ({ role: "hr_admin" }));
const toast = vi.hoisted(() => vi.fn());

vi.mock("@/components/ui/toast", () => ({ useToast: () => ({ toast }) }));
vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({
    session: { permissions: { roles: [auth.role], release_features: { roster: true }, driver_admin: true, permissions: { "employees.write": true } } },
  }),
}));
vi.mock("@/lib/api/client", () => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn() },
  ApiError: class extends Error {},
}));

function currentMonday(): string {
  const today = new Date(localDateIn(DEFAULT_TIMEZONE));
  today.setUTCDate(today.getUTCDate() - ((today.getUTCDay() + 6) % 7));
  return today.toISOString().slice(0, 10);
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
    auth.role = "hr_admin";
    vi.mocked(api.get).mockImplementation(async (path: string, options?: { params?: Record<string, unknown> }) => {
      if (path === "shift-matrix/offices") return [{ id: "office-1", organization_id: "org", name: "Kantor Pusat" }];
      if (path.endsWith("/driver-roster")) return { team: [], duties: [] };
      if (path.startsWith("roster/")) return [];
      if (path === "shift-matrix") return matrixResponse(Number(options?.params?.page ?? 1));
      throw new Error(`unexpected GET ${path}`);
    });
  });

  it("shows the Driver roster only when the shared service filter selects Driver", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Budi Santoso");
    const filter = screen.getByLabelText("Jenis jasa");
    const title = "Penugasan lokasi dan pengganti Driver";
    expect(screen.queryByText(title)).toBeNull();
    await user.selectOptions(filter, "driver");
    expect(await screen.findByText(title)).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith("driver/organizations/org/driver-roster",
      expect.objectContaining({ params: { office_id: "office-1", day: monday } }));
    await user.selectOptions(filter, "cleaning");
    expect(screen.queryByText(title)).toBeNull();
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
        expected_updated_at: matrixResponse(1).updated_at,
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
          expected_updated_at: matrixResponse(1).updated_at,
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
      if (path === "shift-matrix/offices") return [{ id: "office-1", organization_id: "org", name: "Kantor Pusat" }];
      if (path.endsWith("/driver-roster")) return { team: [], duties: [] };
      if (path.startsWith("roster/")) return [];
      if (path === "shift-matrix") return { ...matrixResponse(1), shifts: [] };
      throw new Error(`unexpected GET ${path}`);
    });

    renderPage();

    expect(await screen.findByText(/Lokasi ini belum memiliki template shift aktif/)).toBeInTheDocument();
    const link = screen.getByRole("link", { name: "Buka template shift" });
    expect(link).toHaveAttribute("href", "/shift-templates?office_id=office-1");
    expect(screen.getAllByRole("button", { name: /^Budi Santoso,/ }).length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: /Isi otomatis/ })).toBeDisabled();
  });
  function overrideMatrix(result: () => object) {
    const fallback = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation(async (path, options) =>
      path === "shift-matrix" ? result() : fallback(path, options));
  }

  it("preserves the first assignment when adding a second overnight duty", async () => {
    const user = userEvent.setup();
    const data = matrixResponse(1);
    const night = { ...data.shifts[0], id: "night", code: "M", name: "Malam",
      start_time: "20:00:00", end_time: "04:00:00", crosses_midnight: true };
    let ids = ["shift-pagi"];
    overrideMatrix(() => ({
      ...data, shifts: [...data.shifts, night], published_at: data.updated_at,
      rows: [{ ...data.rows[0], shift_ids: { [monday]: ids } }],
    }));
    vi.mocked(api.put).mockImplementation(async () => { ids = ["shift-pagi", "night"]; return {}; });
    renderPage();
    await screen.findByText("Draf revisi");
    await user.click(screen.getAllByRole("button", { name: /^Budi Santoso,/ })[0]);
    await user.click(screen.getByRole("button", { name: "Tambah shift" }));
    await user.selectOptions(screen.getByLabelText("Shift ke-2"), "night");
    await user.click(screen.getByRole("button", { name: "Simpan ke draf" }));
    expect(await screen.findByRole("button", { name: /Budi Santoso, .*P \+ M/ })).toHaveTextContent("20:00–04:00 +1");
    expect(api.put).toHaveBeenCalledWith("shift-matrix/cell", {
      office_id: "office-1", employee_id: "emp-1", work_date: monday,
      expected_updated_at: data.updated_at, shift_ids: ["shift-pagi", "night"],
    });
  });

  it("distinguishes approved leave, blank and OFF and can clear an explicit day off", async () => {
    const user = userEvent.setup();
    const data = matrixResponse(1);
    const dates = [1, 2, 3].map(n => new Date(Date.parse(monday) + n * 86400000).toISOString().slice(0, 10));
    overrideMatrix(() => ({ ...data, rows: [{ ...data.rows[0], shift_ids: { [monday]: [] },
      leave_dates: dates, leave_types: { [dates[0]]: "annual", [dates[1]]: "sick", [dates[2]]: "permission" } }] }));
    vi.mocked(api.put).mockResolvedValue({});
    renderPage();
    const cells = await screen.findAllByRole("button", { name: /^Budi Santoso,/ });
    ["OFF · Libur", "Cuti disetujui", "Sakit disetujui", "Izin disetujui", "Belum diisi"]
      .forEach((label, index) => expect(cells[index]).toHaveTextContent(label));
    await user.click(cells[1]);
    expect(screen.getByRole("option", { name: /Pagi/ })).toBeDisabled();
    await user.keyboard("{Escape}");
    await user.click(cells[0]);
    await user.selectOptions(screen.getByLabelText("Shift atau libur"), "clear");
    await user.click(screen.getByRole("button", { name: "Simpan ke draf" }));
    expect(api.put).toHaveBeenCalledWith("shift-matrix/cell", expect.objectContaining({ clear: true, work_date: monday }));
  });

  it("blocks publication when the reviewed version differs from the loaded draft", async () => {
    const user = userEvent.setup();
    let version = 0;
    overrideMatrix(() => ({ ...matrixResponse(1), updated_at: "2026-12-07T00:00:0" + version++ + "Z" }));
    renderPage();
    await screen.findByText("Budi Santoso");
    await user.click(screen.getByRole("button", { name: /Periksa dan terbitkan/ }));
    expect(await screen.findByText(/Draf berubah/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Terbitkan jadwal" })).toBeDisabled();
    expect(api.post).not.toHaveBeenCalled();
  });

  it("reviews the full authorized team and distinguishes HR submission from publication", async () => {
    auth.role = "supervisor";
    const user = userEvent.setup();
    vi.mocked(api.post).mockResolvedValue({ status: "pending_approval" });
    renderPage();
    await screen.findByText("Budi Santoso");
    await user.selectOptions(screen.getByLabelText("Jenis jasa"), "cleaning");
    await screen.findByText("Budi Santoso");
    await user.click(screen.getByRole("button", { name: /Periksa dan terbitkan/ }));
    await screen.findByText(/karyawan terdampak/);
    expect(vi.mocked(api.get).mock.calls.filter(([path]) => path === "shift-matrix").at(-1)?.[1]?.params)
      .toEqual({ office_id: "office-1", week_start: monday, page: 1, page_size: 10 });
    await user.type(screen.getByLabelText("Alasan pengecualian"), "Bantuan sementara");
    await user.click(screen.getByRole("button", { name: "Terbitkan jadwal" }));
    await waitFor(() => expect(toast).toHaveBeenCalledWith(expect.objectContaining({ title: "Pengajuan dikirim ke HR" })));
    expect(api.post).toHaveBeenCalledWith("shift-matrix/publish", {
      office_id: "office-1", week_start: monday, expected_updated_at: matrixResponse(1).updated_at, reason: "Bantuan sementara",
    });
  });

  it("hides decisions on own and superseded exception requests", async () => {
    const user = userEvent.setup();
    const fallback = vi.mocked(api.get).getMockImplementation()!;
    const request = { status: "pending", affected: 1, week_start: monday, can_decide: true };
    vi.mocked(api.get).mockImplementation(async (path, options) =>
      path === "shift-matrix/exceptions/office-1" ? [
        { ...request, id: "own", submitted_by_me: true },
        { ...request, id: "old", stale: true },
        { ...request, id: "other", submitted_by_me: false, stale: false },
      ] : fallback(path, options));
    renderPage();
    await user.click(await screen.findByText("Antrean pengecualian HR"));
    await screen.findByText("Perlu keputusan HR lain.");
    expect(screen.getByText(/Draf berubah/)).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Setujui dan terbitkan" })).toHaveLength(1);
    expect(screen.getAllByRole("button", { name: "Tolak" })).toHaveLength(1);
  });

  it("applies only the previewed count at the current version, including a first draft", async () => {
    const user = userEvent.setup();
    overrideMatrix(() => ({ ...matrixResponse(1), updated_at: null }));
    vi.mocked(api.post).mockResolvedValue({ filled: 3 });
    renderPage();
    await screen.findByText("Budi Santoso");
    await user.click(screen.getByRole("button", { name: /Isi otomatis/ }));
    await screen.findByText("3 sel akan diisi.");
    await user.click(screen.getByRole("button", { name: "Isi ke draf" }));
    const params = { office_id: "office-1", week_start: monday, shift_id: "shift-pagi", expected_updated_at: null };
    expect(api.post).toHaveBeenNthCalledWith(1, "shift-matrix/generate", expect.objectContaining({ ...params, preview: true }));
    expect(api.post).toHaveBeenNthCalledWith(2, "shift-matrix/generate", expect.objectContaining({ ...params, expected_filled: 3 }));
  });

  it("restores blank and OFF cells, hours and coverage with undo then reapplies a paste", async () => {
    const user = userEvent.setup();
    const template = matrixResponse(1);
    const next = addDays(monday, 1);
    const last = addDays(monday, 2);
    const values: Record<string, string[]> = { [monday]: ["shift-pagi"], [last]: [] };
    let revision = 0;
    const stamp = () => `2026-12-07T00:00:0${revision}Z`;
    overrideMatrix(() => {
      const count = Object.values(values).flat().length;
      return { ...template, updated_at: stamp(), published_at: template.updated_at,
        rows: [{ ...template.rows[0], shift_ids: { ...values }, total_minutes: count * 420, overtime_minutes: count > 1 ? 60 : 0 }],
        coverage: [{ date: next, shift_id: "shift-pagi", service_line: "security", destination_name: "Gerbang",
          required: 1, scheduled: values[next]?.length ?? 0, shortage: values[next]?.length ? 0 : 1 }],
      };
    });
    vi.mocked(api.post).mockImplementation(async (_, body) => {
      const { cells } = body as { cells: Cell[] };
      const before = cells.map(c => ({ ...c, shift_ids: values[c.work_date] ?? null }));
      for (const cell of cells) {
        if (cell.shift_ids === null) delete values[cell.work_date];
        else values[cell.work_date] = cell.shift_ids;
      }
      revision++;
      return { changed: cells.length, before, weeks: [{ week_start: monday, updated_at: stamp() }] };
    });
    renderPage();
    await screen.findByText("Budi Santoso");
    const button = (name: string) => screen.getByRole("button", { name });
    const cells = () => screen.getAllByRole("button", { name: /^Budi Santoso,/ });
    await user.click(button("Pilih sel"));
    await user.click(cells()[0]);
    await user.click(button("Salin"));
    await user.click(cells()[1]);
    await user.click(cells()[2]);
    await user.click(button("Tempel"));
    await waitFor(() => expect(button("Batalkan")).toBeEnabled());
    expect(screen.getByText("21j")).toBeVisible();
    expect(screen.getByText(/Potensi lembur minggu/)).toHaveTextContent("1j");
    expect(screen.getByText(/Kebutuhan per shift/)).toHaveTextContent("0 target belum terpenuhi");
    await user.click(button("Batalkan"));
    await waitFor(() => expect(button("Ulangi")).toBeEnabled());
    expect(cells()[1]).toHaveTextContent("Belum diisi");
    expect(cells()[2]).toHaveTextContent("OFF");
    expect(screen.getByText(/Kebutuhan per shift/)).toHaveTextContent("1 target belum terpenuhi");
    expect(screen.queryByText(/Potensi lembur minggu/)).toBeNull();
    expect(screen.getAllByText("7j").length).toBeGreaterThan(0);
    expect(api.post).toHaveBeenNthCalledWith(2, "shift-matrix/batch", {
      office_id: "office-1", preview: false, weeks: [{ week_start: monday, expected_updated_at: "2026-12-07T00:00:01Z" }],
      cells: [{ employee_id: "emp-1", work_date: next, shift_ids: null }, { employee_id: "emp-1", work_date: last, shift_ids: [] }],
    });
    await user.click(button("Ulangi"));
    await screen.findByText("21j");
    expect(vi.mocked(api.post).mock.calls.map(([path]) => path)).toEqual(Array(3).fill("shift-matrix/batch"));
    expect(screen.getByText(/Karyawan masih melihat versi terbit/)).toBeVisible();
  });

  it("loads a single civil day and swaps duties across weeks atomically in a month", async () => {
    const user = userEvent.setup();
    const fallback = vi.mocked(api.get).getMockImplementation()!;
    const template = matrixResponse(1);
    const first = "2027-01-03";
    const second = "2027-01-04";
    vi.mocked(api.get).mockImplementation(async (path, options) => {
      if (path !== "shift-matrix") return fallback(path, options);
      const week_start = String(options?.params?.week_start);
      return { ...template, week_start, updated_at: week_start === second ? null : template.updated_at,
        rows: [{ ...template.rows[0], shift_ids: { [first]: ["shift-pagi"], [second]: [] } }] };
    });
    vi.mocked(api.post).mockResolvedValue({ changed: 0 });
    renderPage();
    await screen.findByText("Budi Santoso");
    fireEvent.change(screen.getByLabelText("Tanggal kalender"), { target: { value: first } });
    await user.selectOptions(screen.getByLabelText("Tampilan kalender"), "day");
    await screen.findByText("Budi Santoso");
    expect(screen.getAllByRole("button", { name: /^Budi Santoso,/ })).toHaveLength(1);
    expect(screen.queryByRole("button", { name: /Periksa dan terbitkan/ })).toBeNull();
    await user.selectOptions(screen.getByLabelText("Tampilan kalender"), "month");
    const cells = await screen.findAllByRole("button", { name: /^Budi Santoso,/ });
    expect(cells).toHaveLength(31);
    const dataTransfer = { setData: vi.fn() };
    fireEvent.dragStart(cells[2], { dataTransfer });
    fireEvent.dragOver(cells[3], { dataTransfer });
    fireEvent.drop(cells[3], { dataTransfer });
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("shift-matrix/batch", {
      office_id: "office-1", preview: false,
      weeks: [{ week_start: weekOf(first), expected_updated_at: template.updated_at }, { week_start: second, expected_updated_at: null }],
      cells: [{ employee_id: "emp-1", work_date: first, shift_ids: [] },
        { employee_id: "emp-1", work_date: second, shift_ids: ["shift-pagi"] }],
    }));
  });

  it("resets employee and clipboard selections on a destination change and blocks external drops", async () => {
    const user = userEvent.setup();
    overrideMatrix(() => ({ ...matrixResponse(1), destinations: [{ id: "gate", name: "Gerbang", service_line: "security" }] }));
    renderPage();
    await user.click(await screen.findByLabelText("Pilih Budi Santoso untuk pengisian"));
    await user.click(screen.getByRole("button", { name: "Pilih sel" }));
    await user.click(screen.getAllByRole("button", { name: /^Budi Santoso,/ })[0]);
    await user.click(screen.getByRole("button", { name: "Salin" }));
    await user.selectOptions(screen.getByLabelText("Pos atau area"), "gate");
    await screen.findByText("Budi Santoso");
    expect(api.get).toHaveBeenCalledWith("shift-matrix", expect.objectContaining({ params: expect.objectContaining({ destination_id: "gate" }) }));
    expect(screen.getByLabelText("Pilih Budi Santoso untuk pengisian")).not.toBeChecked();
    expect(screen.queryByRole("button", { name: "Tempel" })).toBeNull();
    fireEvent.drop(screen.getAllByRole("button", { name: /^Budi Santoso,/ })[1]);
    expect(api.post).not.toHaveBeenCalled();
  });

  const scenario = {
    name: "Pemerataan malam", required: 2, filled: 1, shortage: 1, overtime_minutes: 60,
    estimated_cost: 85000, bko: 0, conflicts: 1,
    rows: [{
      work_date: monday, shift_id: "night", shift_name: "Malam", destination_name: "Gerbang",
      required: 2, filled: 1, shortage: 1, reasons: ["Tidak ada kandidat lain dengan sertifikat aktif."],
      picks: [{ employee_id: "emp-1", employee_name: "Budi Santoso", reason: "Paling sedikit tugas malam", alternative: "Siti" }],
    }],
  };

  it("compares weekly simulations with transient preferences and never publishes candidates", async () => {
    const user = userEvent.setup();
    vi.mocked(api.post).mockResolvedValue({ scenarios: [scenario, { ...scenario, name: "Biaya minimum" }] });
    renderPage();
    await user.click(await screen.findByText("Simulasi penjadwalan otomatis"));
    await user.click(screen.getByRole("button", { name: /Preferensi personel/ }));
    await user.selectOptions(await screen.findByLabelText(/Preferensi shift Budi/), "shift-pagi");
    await user.selectOptions(screen.getByLabelText(/Preferensi libur Budi/), "0");
    const rate = screen.getByLabelText(/Tarif lembur per jam/);
    const run = screen.getByRole("button", { name: "Bandingkan skenario" });
    await user.type(rate, "100000001");
    expect(run).toBeDisabled();
    await user.clear(rate);
    await user.type(rate, "85000");
    await user.click(run);
    await screen.findByRole("table", { name: "Perbandingan skenario mingguan" });
    expect(api.post).toHaveBeenCalledTimes(1);
    expect(api.post).toHaveBeenCalledWith("shift-matrix/simulate", {
      office_id: "office-1", week_start: monday, expected_updated_at: matrixResponse(1).updated_at,
      overtime_rate: 85000, preferences: [{ employee_id: "emp-1", shift_id: "shift-pagi", off_weekday: 0 }],
    });
    expect(api.put).not.toHaveBeenCalled();
    expect(screen.getByText("Biaya minimum")).toBeVisible();
    expect(screen.getAllByText(/Rp\s*85.000/)).toHaveLength(2);
    await user.click(screen.getByText("Pemerataan malam · 1 posisi kosong"));
    expect(screen.getAllByText(/Tidak ada kandidat lain/)[0]).toBeVisible();
    expect(screen.getAllByText(/Alternatif · Siti/)[0]).toBeVisible();
    await user.clear(rate);
    expect(screen.queryByText("Biaya minimum")).toBeNull();
  });

  it("omits rates and hides even unexpected cost data for supervisors", async () => {
    auth.role = "supervisor";
    const user = userEvent.setup();
    vi.mocked(api.post).mockResolvedValue({ scenarios: [scenario] });
    renderPage();
    await user.click(await screen.findByText("Simulasi penjadwalan otomatis"));
    expect(screen.queryByLabelText(/Tarif lembur per jam/)).toBeNull();
    await user.click(screen.getByRole("button", { name: "Bandingkan skenario" }));
    await screen.findByText("Pemerataan malam");
    expect(vi.mocked(api.post).mock.calls[0][1]).not.toHaveProperty("overtime_rate");
    expect(screen.queryByText(/Estimasi biaya lembur/)).toBeNull();
    expect(screen.queryByText(/85.000/)).toBeNull();
  });

  it("explains a simulation with no staffing targets", async () => {
    const user = userEvent.setup();
    vi.mocked(api.post).mockResolvedValue({ scenarios: [{ ...scenario, required: 0, rows: [] }] });
    renderPage();
    await user.click(await screen.findByText("Simulasi penjadwalan otomatis"));
    await user.click(screen.getByRole("button", { name: "Bandingkan skenario" }));
    expect(await screen.findByText(/Belum ada target kebutuhan personel/)).toBeVisible();
    expect(screen.queryByRole("table", { name: "Perbandingan skenario mingguan" })).toBeNull();
  });

  const shortage = { date: monday, shift_id: "shift-pagi", service_line: "security", destination_name: "Gerbang",
    required: 20, scheduled: 18, shortage: 2, critical: false };

  it("requires a reason and independent approval even for HR when only 18 of 20 are scheduled", async () => {
    const user = userEvent.setup();
    overrideMatrix(() => ({ ...matrixResponse(1), coverage: [shortage] }));
    vi.mocked(api.post).mockResolvedValue({ status: "pending_approval", shortages: [shortage] });
    renderPage();
    await screen.findByText("Budi Santoso");
    await user.click(screen.getByRole("button", { name: /Periksa dan terbitkan/ }));
    const send = await screen.findByRole("button", { name: "Ajukan persetujuan HR" });
    expect(screen.getByText("18 dari 20 terjadwal · Kurang 2")).toBeVisible();
    expect(send).toBeDisabled();
    await user.type(screen.getByLabelText("Alasan pengecualian"), "Dua petugas sakit");
    await user.click(send);
    await waitFor(() => expect(toast).toHaveBeenCalledWith(expect.objectContaining({ title: "Pengajuan dikirim ke HR" })));
    expect(api.post).toHaveBeenCalledWith("shift-matrix/publish", expect.objectContaining({ reason: "Dua petugas sakit" }));
    expect(toast).not.toHaveBeenCalledWith(expect.objectContaining({ title: "Jadwal terbit" }));
  });

  it("blocks a critical shortfall instead of offering an override", async () => {
    const user = userEvent.setup();
    overrideMatrix(() => ({ ...matrixResponse(1), coverage: [{ ...shortage, critical: true }] }));
    renderPage();
    await screen.findByText("Budi Santoso");
    await user.click(screen.getByRole("button", { name: /Periksa dan terbitkan/ }));
    await screen.findByText(/Target kritis belum terpenuhi/);
    expect(screen.getByRole("button", { name: "Terbitkan jadwal" })).toBeDisabled();
    expect(screen.queryByLabelText("Alasan pengecualian")).toBeNull();
    expect(api.post).not.toHaveBeenCalled();
  });

  it("keeps open follow-up and separate responses per published duty during a draft revision", async () => {
    const user = userEvent.setup();
    const fallback = vi.mocked(api.get).getMockImplementation()!;
    const data = matrixResponse(1);
    const base = { employee_id: "emp-1", employee_name: "Budi Santoso", work_date: monday };
    vi.mocked(api.get).mockImplementation(async (path, options) => {
      if (path === "shift-matrix") return { ...data, published_at: data.updated_at, coverage: [], follow_up: [shortage] };
      if (path === "shift-matrix/responses") return [
        { ...base, shift_id: "morning", shift_name: "Pagi", start_time: "07:00", end_time: "15:00", status: "pending", responded_at: null, note: null },
        { ...base, shift_id: "night", shift_name: "Malam", start_time: "20:00", end_time: "04:00", status: "issue", responded_at: data.updated_at, note: "Perlu pengganti" },
      ];
      return fallback(path, options);
    });
    renderPage();
    await screen.findByText("Draf revisi");
    expect(screen.getByRole("region", { name: "Tindak lanjut jadwal terbit" })).toHaveTextContent("18 dari 20 terjadwal · Kurang 2");
    await user.click(screen.getByRole("button", { name: /Konfirmasi jadwal terbit/ }));
    const table = within(await screen.findByRole("table", { name: "Respons per penugasan" }));
    expect(api.get).toHaveBeenCalledWith("shift-matrix/responses", { params: { office_id: "office-1", week_start: monday } });
    expect(table.getAllByText("Budi Santoso")).toHaveLength(2);
    expect(table.getByText("Belum merespons")).toBeVisible();
    expect(screen.getByText(/tidak berarti menolak atau mangkir/)).toBeVisible();
    await user.selectOptions(screen.getByLabelText("Status konfirmasi"), "issue");
    expect(table.getByText("Perlu pengganti")).toBeVisible();
    expect(table.getByText("20:00–04:00 +1")).toBeVisible();
    expect(table.queryByText("Pagi")).toBeNull();
    expect(api.post).not.toHaveBeenCalled();
  });

  it("records a critical staffing rule and shows the approving HR the precise shortage", async () => {
    const user = userEvent.setup();
    const fallback = vi.mocked(api.get).getMockImplementation()!;
    const target = { service_line: "security", shift_id: "shift-pagi", minimum_people: 20, critical: false };
    vi.mocked(api.get).mockImplementation(async (path, options) => {
      if (path === "shift-matrix/policy/office-1") return { require_weekly_limit_approval: false, staffing_targets: [target] };
      if (path === "shift-matrix/exceptions/office-1") return [
        { id: "other", status: "approved", week_start: monday, affected: 18, shortages: [shortage], follow_up_status: "open" },
      ];
      return fallback(path, options);
    });
    vi.mocked(api.put).mockImplementation(async (_, body) => body);
    renderPage();
    await user.click(await screen.findByLabelText(/Target kritis/));
    await user.click(screen.getByRole("button", { name: "Simpan kebijakan" }));
    await waitFor(() => expect(api.put).toHaveBeenCalledWith("shift-matrix/policy/office-1",
      expect.objectContaining({ staffing_targets: [{ ...target, critical: true }] })));
    await user.click(screen.getByText("Antrean pengecualian HR"));
    expect(await screen.findByText("18 dari 20 terjadwal · Kurang 2")).toBeVisible();
    expect(screen.getByText(/Tindak lanjut terbuka/)).toBeVisible();
  });
});
