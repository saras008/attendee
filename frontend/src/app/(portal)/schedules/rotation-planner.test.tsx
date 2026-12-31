import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { vi, it, expect, beforeEach } from "vitest";
import { api } from "@/lib/api/client";
import { RotationPlanner } from "./rotation-planner";
import { SchedulingAdmin } from "./scheduling-admin";
import type { ShiftMatrixResponse } from "@/lib/api/types";
vi.mock("@/lib/api/client", () => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn() },
}));
const week = "2037-06-01";
const matrix = {
  office_id: "site",
  week_start: week,
  updated_at: "v1",
  shifts: ["Pagi", "Malam"].map((name, i) => ({
    id: String(i),
    name,
    active: true,
    start_time: i ? "22:00" : "06:00",
    end_time: i ? "06:00" : "14:00",
  })),
  rows: [{ employee_id: "person", full_name: "Personel Uji" }],
} as ShiftMatrixResponse;
function mount(
  content = (
    <RotationPlanner
      matrix={matrix}
      office="site"
      week={week}
      scope="account"
      selected={["person"]}
    />
  ),
) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      {content}
    </QueryClientProvider>,
  );
}
const change = (name: RegExp, value: string) =>
  fireEvent.change(screen.getByLabelText(name), { target: { value } });
const open = () => {
  mount();
  fireEvent.click(screen.getByText("Pola rotasi"));
};
beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(api.post).mockResolvedValue({
    filled: 1,
    skipped: 6,
    preview_hash: "plan",
    cells: [{ employee_id: "person", work_date: week, shift_id: "0" }],
  });
});
it("menerapkan siklus dua pagi dua malam dua OFF hanya ke draf yang ditinjau", async () => {
  open();
  change(/Pola siklus/, "0011--");
  change(/^Pagi/, "0");
  change(/^Malam/, "1");
  fireEvent.click(screen.getByText(/Pratinjau rotasi/));
  await screen.findByText(/Personel Uji/);
  expect(api.post).toHaveBeenCalledWith(
    "shift-matrix/rotation",
    expect.objectContaining({
      cycle: ["0", "0", "1", "1", null, null],
      preview: true,
      employee_ids: ["person"],
    }),
  );
  fireEvent.click(screen.getByText("Terapkan ke draf"));
  await screen.findByText(/Draf rotasi tersimpan/);
  expect(api.post).toHaveBeenLastCalledWith(
    "shift-matrix/rotation",
    expect.objectContaining({
      expected_updated_at: "v1",
      preview_hash: "plan",
      expected_filled: 1,
      preview: false,
    }),
  );
});
it("membatalkan pratinjau ketika siklus kustom berubah", async () => {
  open();
  change(/Pola siklus/, "custom");
  change(/^Hari 1/, "0");
  fireEvent.click(screen.getByText("Tambah hari"));
  change(/^Hari 2/, "off");
  fireEvent.click(screen.getByText(/Pratinjau rotasi/));
  await screen.findByText("Terapkan ke draf");
  change(/^Hari 2/, "1");
  expect(screen.queryByText("Terapkan ke draf")).toBeNull();
  expect(api.post).toHaveBeenCalledTimes(1);
});
it("menahan draf yang kedaluwarsa", async () => {
  vi.mocked(api.post).mockRejectedValueOnce(
    Object.assign(new Error("Draf berubah"), { status: 409 }),
  );
  open();
  change(/^Shift kerja/, "0");
  fireEvent.click(screen.getByText(/Pratinjau rotasi/));
  expect(await screen.findByRole("alert")).toHaveTextContent("Draf berubah");
  expect(screen.queryByText("Terapkan ke draf")).toBeNull();
});
it("mempertahankan target saat HR mengatur batas menit", async () => {
  vi.mocked(api.get).mockImplementation(async (path) =>
    path.includes("/policy/")
      ? { require_weekly_limit_approval: true, staffing_targets: [] }
      : [],
  );
  vi.mocked(api.put).mockResolvedValue({
    require_weekly_limit_approval: true,
    staffing_targets: [],
  });
  mount(
    <SchedulingAdmin office="site" shifts={matrix.shifts} scope="account" />,
  );
  await screen.findByLabelText(/Istirahat minimum/);
  change(/Istirahat minimum/, "480");
  change(/Perjalanan minimum/, "30");
  change(/Batas menit/, "1441");
  expect(screen.getByText("Simpan kebijakan")).toBeDisabled();
  change(/Batas menit/, "720");
  fireEvent.click(screen.getByText("Simpan kebijakan"));
  await waitFor(() =>
    expect(api.put).toHaveBeenCalledWith("shift-matrix/policy/site", {
      require_weekly_limit_approval: true,
      staffing_targets: [],
      minimum_rest_minutes: 480,
      travel_minutes: 30,
      max_daily_minutes: 720,
    }),
  );
});
