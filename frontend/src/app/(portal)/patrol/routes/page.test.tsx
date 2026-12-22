import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/ui/toast";
import type { PermissionsPayload } from "@/lib/api/types";

const apiGet = vi.fn();
const apiPost = vi.fn();
const apiPut = vi.fn();
const apiPatch = vi.fn();
const EMPTY_BOARD = { timezone: "Asia/Jakarta", schedule: [], rounds: [], posts: [], post_duties: [] };

const SCHEDULE = [
  {
    employee_id: "e1",
    full_name: "Budi Security",
    employee_number: "SEC-001",
    shift_id: "s1",
    shift_name: "Pagi",
    start_time: "07:00:00",
    end_time: "15:00:00",
  },
];

vi.mock("@/lib/api/client", () => ({
  api: {
    get: (...args: unknown[]) => apiGet(...args),
    post: (...args: unknown[]) => apiPost(...args),
    put: (...args: unknown[]) => apiPut(...args),
    patch: (...args: unknown[]) => apiPatch(...args),
  },
}));

vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({
    session: {
      user: { id: "u1", full_name: "Supervisor" },
      permissions: {
        roles: ["supervisor"],
        permissions: { "employees.read": true },
      } as unknown as PermissionsPayload,
    },
  }),
}));

vi.mock("@/lib/auth/permissions", () => ({
  hasAnyRole: () => true,
}));

vi.mock("@/components/shared/entity-pickers", () => ({
  OfficePicker: ({ value, onChange, ariaLabel }: { value: string; onChange: (v: string) => void; ariaLabel?: string }) => (
    <select aria-label={ariaLabel} value={value} onChange={(event) => onChange(event.target.value)}>
      <option value="">Semua site</option>
      <option value="o1">Kantor Pusat</option>
    </select>
  ),
}));

vi.mock("./checkpoint-map", () => ({ CheckpointMap: () => null }));
vi.mock("./checkpoint-label", () => ({ CheckpointLabel: () => null }));
import PatrolRoutesPage from "./page";

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <PatrolRoutesPage />
      </ToastProvider>
    </QueryClientProvider>,
  );
}

describe("Patrol Routes page", () => {
  beforeEach(() => {
    apiGet.mockReset();
    apiPost.mockReset();
    apiPut.mockReset();
    apiPatch.mockReset();
    apiGet.mockImplementation((path: string) => {
      if (path === "guard/routes" || path === "guard/route-assignments") return Promise.resolve([]);
      if (path === "guard/checkpoints") return Promise.resolve({ items: [] });
      if (path === "guard/security-schedule") return Promise.resolve(SCHEDULE);
      if (path === "guard/shift-operations") return Promise.resolve(EMPTY_BOARD);
      return Promise.resolve([]);
    });
    apiPost.mockResolvedValue({ id: "created" });
  });

  it("assigns a route to a security employee from the published schedule", async () => {
    apiGet.mockImplementation((path: string) => {
      if (path === "guard/routes") return Promise.resolve([{ id: "r1", office_id: "o1", code: "RUTE-A", name: "Rute Pagi", description: "", status: "active", checkpoint_count: 2 }]);
      if (path === "guard/route-assignments") return Promise.resolve([]);
      if (path === "guard/checkpoints") return Promise.resolve({ items: [] });
      if (path === "guard/security-schedule") return Promise.resolve(SCHEDULE);
      if (path === "guard/shift-operations") return Promise.resolve(EMPTY_BOARD);
      return Promise.resolve([]);
    });
    const user = userEvent.setup();
    renderPage();

    await user.click(await screen.findByRole("tab", { name: "Penugasan Rute" }));
    await user.click(await screen.findByRole("button", { name: /Tugaskan Rute/i }));
    await user.selectOptions(screen.getByLabelText("Rute"), "r1");
    await user.clear(screen.getByLabelText(/^Tanggal tugas$/));
    await user.type(screen.getByLabelText(/^Tanggal tugas$/), "2026-06-03");

    const select = screen.getByLabelText("Petugas sekuriti terjadwal");
    await waitFor(() => expect(select).not.toBeDisabled());
    await user.selectOptions(select, "e1");
    await user.click(screen.getByRole("button", { name: "Simpan Penugasan" }));

    await waitFor(() => {
      expect(apiPost).toHaveBeenCalledWith("guard/route-assignments", {
        route_id: "r1", employee_id: "e1", duty_date: "2026-06-03",
      });
    });
  });

  it("creates an unassigned timed round from a ready route", async () => {
    apiGet.mockImplementation((path: string) => {
      if (path === "guard/routes") return Promise.resolve([
        { id: "r1", office_id: "o1", code: "RUTE-A", name: "Rute Pagi", status: "active", checkpoint_count: 2 },
      ]);
      if (path === "guard/shift-operations") return Promise.resolve({ ...EMPTY_BOARD, schedule: SCHEDULE });
      return Promise.resolve([]);
    });
    const user = userEvent.setup();
    renderPage();
    await user.click(screen.getByRole("tab", { name: "Daftar Rute" }));
    await user.click(await screen.findByRole("button", { name: "Jadwalkan Putaran" }));
    await user.click(await screen.findByRole("button", { name: "Simpan" }));
    await waitFor(() => expect(apiPost).toHaveBeenCalledWith("guard/route-assignments", expect.objectContaining({
      route_id: "r1", shift_id: "s1", employee_id: null,
      planned_start: expect.stringMatching(/T07:00\+07:00$/),
      planned_end: expect.stringMatching(/T15:00\+07:00$/),
    })));
  });

  it("previews a weekly patrol plan and saves the chosen worker", async () => {
    apiGet.mockImplementation((path: string) => {
      if (path === "guard/routes") return Promise.resolve([
        { id: "r1", office_id: "o1", name: "Gerbang", status: "active", checkpoint_count: 2 },
      ]);
      if (path === "guard/shift-operations") return Promise.resolve({ ...EMPTY_BOARD, schedule: SCHEDULE });
      if (path === "guard/weekly-pattern") return Promise.resolve({ rounds: [] });
      return Promise.resolve([]);
    });
    apiPost.mockImplementation((path: string) => path.endsWith("/preview") ? Promise.resolve({
      preview_token: "preview", timezone: "Asia/Jakarta", days_without_shift: [],
      rounds: [{ id: "round-1", route_name: "Gerbang", shift_name: "Pagi", employee_id: "e1",
        planned_start: "2026-06-03T07:00:00+07:00", planned_end: "2026-06-03T07:30:00+07:00",
        workers: [{ id: "e1", name: "Budi" }, { id: "e2", name: "Sari" }] }],
    }) : Promise.resolve({ created: [{}], skipped: [] }));
    const user = userEvent.setup();
    renderPage();
    await user.click(screen.getByRole("tab", { name: "Daftar Rute" }));
    await user.click(await screen.findByRole("button", { name: "Jadwalkan Putaran" }));
    await user.click(await screen.findByRole("button", { name: "Rencana Patroli Mingguan" }));
    await user.click(screen.getByRole("button", { name: "Pratinjau Minggu" }));
    await user.selectOptions(await screen.findByLabelText(/Petugas Gerbang/), "e2");
    await user.click(screen.getByRole("button", { name: "Simpan Putaran Terpilih" }));
    expect(await screen.findByText("1 putaran disimpan · 0 dilewati")).toBeInTheDocument();
    expect(apiPost).toHaveBeenCalledWith("guard/weekly-planning/apply", expect.objectContaining({
      office_id: "o1", preview_token: "preview", workers: { "round-1": "e2" },
    }));
  });

  it("opens the latest published draft and lists rounds that need attention", async () => {
    apiGet.mockImplementation((path: string) => {
      if (path === "guard/routes") return Promise.resolve([
        { id: "r1", office_id: "o1", name: "Gerbang", status: "active", checkpoint_count: 2 },
      ]);
      if (path === "guard/weekly-pattern") return Promise.resolve({ rounds: [] });
      if (path === "guard/shift-operations") return Promise.resolve({
        ...EMPTY_BOARD, schedule: SCHEDULE,
        patrol_draft_published_at: "2026-06-01T00:00:00Z",
        attention: { "old-round": ["roster_changed"] },
        rounds: [{ id: "old-round", route_name: "Putaran terdampak", shift_id: "old-shift",
          employee_id: "e1", checkpoint_total: 2, scanned_count: 0 }],
      });
      return Promise.resolve([]);
    });
    apiPost.mockResolvedValue({
      rounds: [], days_without_shift: [], draft_published_at: "2026-06-01T00:00:00Z", timezone: "Asia/Jakarta",
    });
    const user = userEvent.setup();
    renderPage();
    await user.click(screen.getByRole("tab", { name: "Daftar Rute" }));
    await user.click(await screen.findByRole("button", { name: "Jadwalkan Putaran" }));
    await user.click(await screen.findByRole("button", { name: "Perlu Tindakan · 1" }));
    expect(screen.getByText("Roster berubah")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Rencana Patroli Mingguan" }));
    expect(await screen.findByText("Draf berdasarkan jadwal shift terbit.")).toBeInTheDocument();
    expect(apiPost).toHaveBeenCalledWith("guard/weekly-planning/preview", expect.objectContaining({ office_id: "o1" }));
  });

  it("shows pattern revisions and operational totals for the selected week", async () => {
    apiGet.mockImplementation((path: string) => {
      if (path === "guard/routes") return Promise.resolve([
        { id: "r1", office_id: "o1", name: "Gerbang Utama", status: "active", checkpoint_count: 2 },
      ]);
      if (path === "guard/shift-operations") return Promise.resolve({ ...EMPTY_BOARD, schedule: SCHEDULE });
      if (path === "guard/weekly-pattern") return Promise.resolve({ rounds: [] });
      if (path === "guard/weekly-pattern/history") return Promise.resolve([
        { id: 5, effective_from: "2026-06-08", round_count: 1, author: "Danru", rounds: [
          { route_id: "r1", offset_minutes: 30, duration_minutes: 20 },
        ] },
      ]);
      if (path === "guard/weekly-planning/summary") return Promise.resolve({
        office_name: "Kantor Pusat", shifts: [
          { shift_id: "s1", shift_name: "Pagi", assigned: 4, vacant: 2, reassigned: 1, missed: 2 },
        ],
      });
      return Promise.resolve([]);
    });
    const user = userEvent.setup();
    renderPage();
    await user.click(screen.getByRole("tab", { name: "Daftar Rute" }));
    await user.click(await screen.findByRole("button", { name: "Jadwalkan Putaran" }));
    await user.click(await screen.findByRole("button", { name: "Rencana Patroli Mingguan" }));
    await user.click(screen.getByRole("button", { name: "Riwayat Revisi" }));
    await user.click(await screen.findByText(/Berlaku 2026-06-08/));
    expect(screen.getByText(/durasi 20 menit/)).toBeVisible();
    await user.click(screen.getByText("Ringkasan Putaran Tersimpan"));
    expect(await screen.findByRole("columnheader", { name: "Terlewat" })).toBeVisible();
    expect(screen.getByRole("cell", { name: "4" })).toBeVisible();
  });

  it("renders route and assignment tabs", async () => {
    renderPage();
    expect(screen.getByRole("heading", { name: "Patroli — Rute" })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: /Buat Rute/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Daftar Rute" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Penugasan Rute" })).toBeInTheDocument();
  });

  it("shows readable route and employee labels for assignments", async () => {
    apiGet.mockImplementation((path: string) => {
      if (path === "guard/routes") return Promise.resolve([]);
      if (path === "guard/route-assignments") {
        return Promise.resolve([{
          id: "assignment-1",
          route_id: "route-uuid",
          employee_id: "employee-uuid",
          route_name: "Rute Pagi Lobby",
          route_code: "RUTE-PAGI",
          employee_name: "Budi Security",
          employee_number: "SEC-001",
          duty_date: "2026-12-09",
        }]);
      }
      if (path === "guard/shift-operations") return Promise.resolve(EMPTY_BOARD);
      return Promise.resolve([]);
    });
    const user = userEvent.setup();
    renderPage();

    await user.click(await screen.findByRole("tab", { name: "Penugasan Rute" }));
    expect(await screen.findByText("Rute Pagi Lobby")).toBeInTheDocument();
    expect(screen.getByText("RUTE-PAGI")).toBeInTheDocument();
    expect(screen.getByText("Budi Security")).toBeInTheDocument();
    expect(screen.getByText("SEC-001")).toBeInTheDocument();
    expect(screen.queryByText("route-uuid")).not.toBeInTheDocument();
    expect(screen.queryByText("employee-uuid")).not.toBeInTheDocument();
  });

  it("creates a route via the live API", async () => {
    const user = userEvent.setup();
    renderPage();

    await user.selectOptions(screen.getByLabelText("Filter site rute"), "o1");
    await user.click(await screen.findByRole("button", { name: /Buat Rute/i }));
    await user.selectOptions(screen.getByLabelText("Lokasi rute"), "o1");
    await user.type(screen.getByLabelText("Kode"), "RUTE-A");
    await user.type(screen.getByLabelText("Nama rute"), "Rute Pagi");
    await user.click(screen.getByRole("button", { name: "Simpan Draf Rute" }));

    await waitFor(() => {
      expect(apiPost).toHaveBeenCalledWith("guard/routes", {
        office_id: "o1", code: "RUTE-A", name: "Rute Pagi", description: "", status: "draft",
      });
    });
  });

  it("creates a geofenced QR checkpoint via the live API", async () => {
    const user = userEvent.setup();
    renderPage();

    await user.click(await screen.findByRole("button", { name: /Buat Checkpoint/i }));
    await user.selectOptions(screen.getByLabelText("Lokasi checkpoint"), "o1");
    await user.type(screen.getByLabelText("Nama checkpoint"), "Pintu Gerbang");
    await user.type(screen.getByLabelText("Kode checkpoint"), "GATE-01");
    await user.type(screen.getByLabelText("Token QR"), "gate-01-unique-token");
    await user.type(screen.getByLabelText("Latitude checkpoint"), "-6.5149427");
    await user.type(screen.getByLabelText("Longitude checkpoint"), "106.8060391");
    await user.click(screen.getByRole("button", { name: "Simpan Checkpoint" }));

    await waitFor(() => {
      expect(apiPost).toHaveBeenCalledWith("guard/checkpoints", {
        office_id: "o1",
        name: "Pintu Gerbang",
        code: "GATE-01",
        qr_token: "gate-01-unique-token",
        latitude: -6.5149427,
        longitude: 106.8060391,
        geofence_radius_meters: 50,
      });
    });
  });

  it("creates an indoor primary-QR checkpoint without a GPS pin", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: /Buat Checkpoint/i }));
    await user.selectOptions(screen.getByLabelText("Lokasi checkpoint"), "o1");
    await user.type(screen.getByLabelText("Nama checkpoint"), "Ruang Pompa");
    await user.type(screen.getByLabelText("Kode checkpoint"), "B2-POMPA");
    await user.type(screen.getByLabelText("Token QR"), "indoor-test-token");
    await user.selectOptions(screen.getByLabelText("Metode verifikasi"), "qr_primary");
    await user.type(screen.getByRole("textbox", { name: /Lantai atau penanda fisik/ }), "Basement B2");
    await user.click(screen.getByRole("button", { name: "Simpan Checkpoint" }));
    await waitFor(() => expect(apiPost).toHaveBeenCalledWith("guard/checkpoints", expect.objectContaining({
      latitude: null, longitude: null, verification_method: "qr_primary", indoor_reference: "Basement B2",
    })));
  });

  it("reviews a field draft and issues its label after approval", async () => {
    apiGet.mockImplementation((path: string) => path === "guard/checkpoints/catalog"
      ? Promise.resolve({ total: 1, pages: 1, items: [{
        id: "draft", name: "Pompa B2", code: "B2", office_id: "o1", office_name: "Gedung A",
        status: "inactive", field_draft: true, can_approve: true, has_reference_photo: true,
        indoor_reference: "Basement B2", routes: [],
      }] })
      : Promise.resolve([]));
    apiPost.mockResolvedValue({ name: "Pompa B2", code: "B2", qr_token: "issued-token" });
    const user = userEvent.setup();
    renderPage();
    await user.click(screen.getByRole("tab", { name: "Daftar Checkpoint" }));
    await user.click(await screen.findByRole("button", { name: "Tinjau draf" }));
    expect(screen.getByRole("link", { name: "Buka foto referensi" })).toHaveAttribute(
      "href", "/api/backend/guard/checkpoints/draft/reference-photo",
    );
    const approve = screen.getByRole("button", { name: "Setujui dan aktifkan" });
    expect(approve).toBeDisabled();
    await user.type(screen.getByLabelText("Alasan persetujuan"), "Posisi label sudah diperiksa.");
    await user.click(approve);
    expect(await screen.findByText("Checkpoint aktif · cetak label")).toBeVisible();
    expect(apiPost).toHaveBeenCalledWith("guard/checkpoints/draft/approve-draft", {
      reason: "Posisi label sudah diperiksa.",
    });
  });

  it("shows affected routes and blocks deactivation while a scheduled round uses the point", async () => {
    apiGet.mockImplementation((path: string, options?: { params?: { status?: string } }) => {
      if (path === "guard/checkpoints/catalog") return Promise.resolve({ items: [{
        id: "p1", office_id: "o1", name: "Pintu gerbang", code: "GATE", office_name: "Kantor Pusat", status: "active",
        routes: [{ id: "r1", name: "Rute Malam", status: "active" }],
      }], pages: 1, total: options?.params?.status === "active" ? 24 : 30 });
      if (path === "guard/checkpoints/p1/impact") return Promise.resolve({
        routes: [{ id: "r1", name: "Rute Malam", status: "active" }],
        assignments: [{ id: "a1", route_name: "Rute Malam", duty_date: "2026-12-13" }],
      });
      return Promise.resolve([]);
    });
    const user = userEvent.setup();
    renderPage();
    await user.click(screen.getByRole("tab", { name: "Daftar Checkpoint" }));
    expect(await screen.findByText("24 checkpoint aktif")).toBeVisible();
    await user.click(await screen.findByRole("button", { name: "Nonaktifkan" }));
    expect(await screen.findByText("Rute Malam · 2026-12-13")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Konfirmasi" })).toBeDisabled();
    expect(apiPatch).not.toHaveBeenCalled();
  });

  it("shows the remaining checkpoint before confirming finalization", async () => {
    const user = userEvent.setup();
    apiGet.mockImplementation((path: string) => {
      if (path === "guard/route-assignments") return Promise.resolve([{
        id: "a1", employee_id: "e1", route_id: "r1", route_name: "Rute Malam", route_code: "NIGHT",
        employee_name: "Petugas Security", employee_number: "SEC-1", duty_date: "2026-06-03",
        checkpoint_total: 2, scanned_count: 1, skipped_count: 0, finalized_at: null,
      }]);
      if (path === "guard/route-assignments/a1/progress") return Promise.resolve({
        assignment_id: "a1", preview_token: "preview-1", finalized_at: null,
        checkpoints: [
          { id: "p1", name: "Pintu Utama", position: 0, status: "scanned" },
          { id: "p2", name: "Pos Belakang", position: 1, status: "missing" },
        ],
      });
      if (path === "guard/checkpoints") return Promise.resolve({ items: [] });
      if (path === "guard/shift-operations") return Promise.resolve(EMPTY_BOARD);
      return Promise.resolve([]);
    });
    renderPage();
    await user.click(screen.getByRole("tab", { name: "Penugasan Rute" }));
    await user.click(await screen.findByRole("button", { name: "Tinjau hasil" }));
    expect(await screen.findByText(/Pos Belakang/)).toBeInTheDocument();
    expect(screen.getByText(/1 checkpoint yang belum dikunjungi akan dicatat/)).toBeInTheDocument();
    expect(apiPost).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Selesaikan Putaran" }));
    await waitFor(() => expect(apiPost).toHaveBeenCalledWith("guard/route-assignments/a1/finalize", { preview_token: "preview-1" }));
  });

});
