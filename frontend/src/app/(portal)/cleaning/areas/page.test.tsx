import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/ui/toast";
import type { PermissionsPayload } from "@/lib/api/types";

const apiGet = vi.fn();
const apiPost = vi.fn();
const apiPatch = vi.fn();

vi.mock("@/lib/api/client", () => ({
  api: {
    get: (...args: unknown[]) => apiGet(...args),
    post: (...args: unknown[]) => apiPost(...args),
    patch: (...args: unknown[]) => apiPatch(...args),
  },
}));

vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({
    session: {
      user: { id: "u1", full_name: "Admin" },
      permissions: {
        roles: ["office_admin"],
        permissions: { "employees.read": true },
      } as unknown as PermissionsPayload,
    },
    can: (key: string) => key === "employees.read",
  }),
}));

vi.mock("@/components/shared/entity-pickers", () => ({
  OfficePicker: ({ value, onChange, ariaLabel }: { value: string; onChange: (v: string) => void; ariaLabel?: string }) => (
    <select aria-label={ariaLabel} value={value} onChange={(event) => onChange(event.target.value)}>
      <option value="">Semua site</option>
      <option value="o1">Kantor Pusat</option>
    </select>
  ),
  EmployeePicker: () => null,
}));

import CleaningAreasPage from "./page";

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <CleaningAreasPage />
      </ToastProvider>
    </QueryClientProvider>,
  );
}

describe("Cleaning Areas page", () => {
  beforeEach(() => {
    apiGet.mockReset();
    apiPost.mockReset();
    apiPatch.mockReset();
    apiGet.mockImplementation((path: string) => {
      if (path === "cleaning/site-options") return Promise.resolve({ items: [{ id: "o1", name: "Kantor Pusat", code: "HQ", ready: false }] });
      if (path === "offices") return Promise.resolve({ items: [{ id: "o1", name: "Kantor Pusat" }] });
      if (path === "employees") return Promise.resolve({ items: [] });
      if (path === "cleaning/areas" || path === "cleaning/area-assignments") return Promise.resolve([]);
      if (path === "roster/assignments") return Promise.resolve([]);
      return Promise.resolve([]);
    });
    apiPost.mockResolvedValue({ id: "created" });
  });

  it("renders the area directory and create action", async () => {
    renderPage();
    expect(screen.getByRole("heading", { name: "Kebersihan — Area" })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: /Buat Area/i })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Area & Checklist" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Penugasan Area" })).toBeInTheDocument();
  });

  it("previews a saved weekly pattern before applying it to a published roster", async () => {
    const user = userEvent.setup();
    const rule = { area_id: "a1", shift_id: "s1", weekday: 0, supervisor_id: null, duration_minutes: 90, start_offset_minutes: 0 };
    apiGet.mockImplementation(async (path: string) => {
      if (path === "offices") return { items: [{ id: "o1", name: "Kantor Pusat" }] };
      if (path === "offices/o1") return { id: "o1", name: "Kantor Pusat" };
      if (path === "cleaning/site-options") return { items: [{ id: "o1", name: "Kantor Pusat", code: "HQ", readiness: "assigned" }] };
      if (path === "cleaning/week-patterns") return {
        areas: [{ id: "a1", name: "Lobi", workers_required: 2 }], shifts: [{ id: "s1", name: "Pagi" }],
        teams: [], patterns: [{ id: "p1", name: "Pola Pagi", version: 1, rules: [rule], last_run: null }],
      };
      return [];
    });
    apiPost.mockImplementation(async (_path, body) => ({
      week_start: body.week_start, preview_token: "test-preview", applied: Boolean(body.preview_token),
      rows: [{ area_id: "a1", area_name: "Lobi", shift_id: "s1", duty_date: body.week_start,
        status: body.preview_token ? "created" : "ready", workers: [{ id: "e1", name: "Rina" }, { id: "e2", name: "Dedi" }],
      }],
    }));
    renderPage();
    await user.click(screen.getByRole("tab", { name: "Pola Mingguan" }));
    await user.click(screen.getByRole("combobox", { name: "Pilih site klien" }));
    await user.click(await screen.findByRole("button", { name: /Kantor Pusat/ }));
    await user.selectOptions(await screen.findByLabelText("Pola tersimpan"), "p1");
    await user.click(screen.getByRole("button", { name: "Tinjau penugasan" }));
    expect(await screen.findByText("Rina, Dedi")).toBeInTheDocument();
    expect(apiPost).toHaveBeenLastCalledWith("cleaning/week-patterns/p1/run", expect.objectContaining({ preview_token: undefined }));
    await user.click(screen.getByRole("button", { name: "Terapkan minggu ini" }));
    expect(await screen.findByText("1 dibuat · 0 perlu penugasan")).toBeInTheDocument();
    expect(apiPost).toHaveBeenLastCalledWith("cleaning/week-patterns/p1/run", expect.objectContaining({ preview_token: "test-preview" }));
  });

  it("creates an area with a checklist item via the live API", async () => {
    const user = userEvent.setup();
    renderPage();

    await user.click(screen.getByRole("combobox", { name: "Pilih site klien" }));
    await user.click(await screen.findByRole("button", { name: /Kantor Pusat/ }));
    await user.click(await screen.findByRole("button", { name: /Buat Area/i }));
    await user.selectOptions(screen.getByLabelText("Site area"), "o1");
    await user.type(screen.getByLabelText("Kode area"), "LOBBY-1");
    await user.type(screen.getByLabelText("Nama area"), "Lobby Utama");
    await user.type(screen.getByLabelText("Kode checklist 1"), "LANTAI");
    await user.type(screen.getByLabelText("Label checklist 1"), "Lantai bersih");
    await user.click(screen.getByRole("button", { name: "Simpan Area" }));

    await waitFor(() => {
      expect(apiPost).toHaveBeenCalledWith(
        "cleaning/areas",
        expect.objectContaining({
          code: "LOBBY-1",
          name: "Lobby Utama",
          checklist_items: [{ code: "LANTAI", label: "Lantai bersih", required: true }],
        }),
      );
    });
  });

  it("offers active cleaning roster assignments with employee names", async () => {
    const user = userEvent.setup();
    apiGet.mockImplementation((path: string) => {
      if (path === "offices") return Promise.resolve({ items: [{ id: "o1", name: "Kantor Pusat" }] });
      if (path === "employees") {
        return Promise.resolve({ items: [{ id: "emp-c", full_name: "Budi Cleaning" }] });
      }
      if (path === "cleaning/areas") {
        return Promise.resolve([{
          id: "area-1", code: "LOBBY", name: "Lobby", office_id: "o1", checklist_items: [],
        }]);
      }
      if (path === "cleaning/area-assignments") return Promise.resolve([]);
      if (path === "roster/assignments") {
        return Promise.resolve([{
          id: "ra-1",
          employee_id: "emp-c",
          office_id: "o1",
          service_line: "cleaning",
          status: "assigned",
          duty_date: "2026-12-10",
          planned_start: "2026-12-10T07:00:00+07:00",
          planned_end: "2026-12-10T15:00:00+07:00",
        }]);
      }
      return Promise.resolve([]);
    });

    renderPage();
    await user.click(screen.getByRole("tab", { name: "Penugasan Area" }));
    await user.click(await screen.findByRole("button", { name: /Hubungkan ke Shift/i }));

    const option = await screen.findByRole("option", { name: /Budi Cleaning/ });
    expect(option).toHaveAttribute("value", "ra-1");
    expect(apiGet).toHaveBeenCalledWith("roster/assignments", {
      params: { office_id: "o1", duty_date: undefined },
    });
    await user.selectOptions(screen.getByLabelText("Petugas dan shift"), "ra-1");
    expect(screen.getByLabelText("Mulai (WIB)")).toHaveValue("2026-12-10T07:00");
    expect(screen.getByLabelText("Selesai (WIB)")).toHaveValue("2026-12-10T15:00");
    await user.click(screen.getByRole("button", { name: "Simpan Penugasan" }));
    await waitFor(() => expect(apiPost).toHaveBeenCalledWith(
      "cleaning/area-assignments",
      expect.objectContaining({
        cleaning_area_id: "area-1",
        roster_assignment_id: "ra-1",
        planned_start: "2026-12-10T00:00:00.000Z",
        planned_end: "2026-12-10T08:00:00.000Z",
      }),
    ));
  });

  it("assigns an area directly from a published shift", async () => {
    const user = userEvent.setup();
    apiGet.mockImplementation((path: string) => {
      if (path === "shift-matrix/offices") return Promise.resolve([{ id: "o1", name: "Kantor Pusat", timezone: "Asia/Makassar" }]);
      if (path === "offices") return Promise.resolve({ items: [] });
      if (path === "cleaning/shift-board") return Promise.resolve({
        timezone: "Asia/Makassar", published: true,
        areas: [{ id: "a1", name: "Lobby", code: "L1" }],
        workers: [{
          id: "w1", name: "Petugas Cleaning", shift_id: "s1", shift_name: "Pagi", on_leave: false,
          planned_start: "2026-12-13T07:00:00+08:00", planned_end: "2026-12-13T15:00:00+08:00",
        }],
        assignments: [],
      });
      return Promise.resolve([]);
    });
    renderPage();
    await user.click(screen.getByRole("tab", { name: "Shift Ini" }));
    await user.click(await screen.findByRole("button", { name: /^Tugaskan$/ }));
    await user.selectOptions(screen.getByLabelText("Petugas"), "w1");
    expect(screen.getByLabelText("Mulai (WITA)")).toHaveValue("2026-12-13T07:00");
    expect(screen.getByLabelText("Selesai (WITA)")).toHaveValue("2026-12-13T15:00");
    await user.click(screen.getByRole("button", { name: /Simpan penugasan/i }));
    await waitFor(() => expect(apiPost).toHaveBeenCalledWith("cleaning/shift-board/assignments", expect.objectContaining({
      cleaning_area_id: "a1", employee_id: "w1", shift_id: "s1",
      planned_start: "2026-12-13T07:00:00+08:00", planned_end: "2026-12-13T15:00:00+08:00",
    })));
  });


  it("publishes a new checklist version with the edited item order", async () => {
    const user = userEvent.setup();
    apiGet.mockImplementation((path: string) => {
      if (path === "offices") return Promise.resolve({ items: [{ id: "o1", name: "Pusat" }] });
      if (path === "cleaning/areas") return Promise.resolve([{
        id: "a1", office_id: "o1", code: "LOBBY", name: "Lobby", status: "active", checklist_version: 3,
        checklist_items: [
          { code: "FLOOR", label: "Periksa lantai", required: true },
          { code: "GLASS", label: "Periksa kaca", required: false },
        ],
      }]);
      return Promise.resolve([]);
    });
    apiPatch.mockResolvedValue({ id: "a1", checklist_version: 4 });
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Edit checklist" }));
    await user.click(screen.getByRole("button", { name: "Naikkan langkah 2" }));
    await user.click(screen.getByRole("button", { name: "Terbitkan checklist" }));
    await waitFor(() => expect(apiPatch).toHaveBeenCalledWith("cleaning/areas/a1", expect.objectContaining({
      expected_checklist_version: 3,
      checklist_items: [
        { code: "GLASS", label: "Periksa kaca", required: false },
        { code: "FLOOR", label: "Periksa lantai", required: true },
      ],
    })));
  });


  it("submits targeted rework from the inspection queue", async () => {
    const user = userEvent.setup();
    apiGet.mockImplementation((path: string) => {
      if (path === "shift-matrix/offices") return Promise.resolve([{ id: "o1", name: "Kantor Pusat", timezone: "Asia/Jakarta" }]);
      if (path === "offices") return Promise.resolve({ items: [] });
      if (path === "cleaning/shift-board") return Promise.resolve({
        timezone: "Asia/Jakarta", published: true,
        areas: [{ id: "a1", name: "Lobby", code: "L1", is_priority: true }],
        workers: [{
          id: "w1", name: "Petugas Cleaning", shift_id: "s1", shift_name: "Pagi", on_leave: false,
          planned_start: "2026-12-13T07:00:00+07:00", planned_end: "2026-12-13T15:00:00+07:00",
        }],
        assignments: [{
          id: "assignment-1", area_id: "a1", employee_id: "w1", employee_name: "Petugas Cleaning", shift_id: "s1",
          planned_start: "2026-12-13T07:00:00+07:00", planned_end: "2026-12-13T15:00:00+07:00",
          work_status: "completed", inspection_status: "pending", checklist_activity_id: "checklist-1",
          completed_required: 1, required: 1, sequence: 0,
          checklist_items: [{ code: "GLASS", label: "Kaca bersih", required: true }],
          completed_item_codes: ["GLASS"], rework_item_codes: [], submitted_note: "Area siap diperiksa",
        }],
      });
      return Promise.resolve([]);
    });
    renderPage();
    await user.click(screen.getByRole("tab", { name: "Shift Ini" }));
    await user.click(await screen.findByRole("button", { name: /^Perlu diperiksa/ }));
    await user.click(screen.getByRole("button", { name: "Periksa hasil" }));
    expect(screen.getByText(/Area siap diperiksa/)).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("Keputusan"), "rework");
    await user.click(screen.getByRole("checkbox", { name: /Kaca bersih/ }));
    await user.type(screen.getByLabelText("Alasan perbaikan"), "Bersihkan sisi luar");
    await user.click(screen.getByRole("button", { name: "Simpan keputusan" }));
    await waitFor(() => expect(apiPost).toHaveBeenCalledWith("cleaning/inspections", expect.objectContaining({
      area_assignment_id: "assignment-1", checklist_activity_id: "checklist-1",
      decision: "rework", notes: "Bersihkan sisi luar", rework_item_codes: ["GLASS"],
    })));
  });

});
