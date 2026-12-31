import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import { BkoOfficeSelector, BkoPanel } from "./bko-panel";
import { SwapReview } from "./swap-review";
import { SchedulingAdmin } from "./scheduling-admin";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), post: vi.fn(), put: vi.fn() } }));

const day = "2027-02-01";
const times = { planned_start: "2027-02-01T13:00:00Z", planned_end: "2027-02-01T21:00:00Z" };
const impact = { cross_site: true, origin_name: "Utara", origin_minutes: 1200, overtime_minutes: 90 };
const request = { ...times, ...impact, id: "req", office_name: "Selatan", office_timezone: "Asia/Jakarta",
  post_name: "Gerbang", emergency: true, kind: "replacement", status: "origin", history: [], duty_date: day,
  employee_name: "Rina", needed_delta: 0, reason: "Sakit", created_at: times.planned_start, can_decide: true };
const props = { scope: "me", office: "site", zone: "Asia/Jakarta", date: day };
const plan = { ...times, office_id: "site", post_id: "gate", duty_date: day, shift_id: "night" };

function mount(component: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}>{component}</QueryClientProvider>);
  return userEvent.setup();
}
const button = (name: string | RegExp) => screen.getByRole("button", { name });
beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(api.get).mockImplementation(async path => {
    if (path === "roster/posts") return [{ id: "gate", name: "Gerbang", service_line: "security" }];
    if (path === "roster/assignments") return [{ ...times, id: "duty", employee_id: "first",
      employee_name: "Siti", status: "assigned", shift_id: "night" }];
    if (path === "roster/bko/shifts") return [{ ...times, id: "night", label: "Malam" }];
    if (path === "roster/bko/requests") return [request];
    throw new Error(path);
  });
  vi.mocked(api.post).mockImplementation(async path => {
    if (path === "roster/bko/candidates") return [
      { ...impact, employee_name: "Rina", employee_id: "cross", priority: 5 },
      { ...impact, employee_name: "Joko", employee_id: "local", priority: 1, cross_site: false,
        overtime_minutes: 0, origin_name: "Selatan", reserve: true },
    ];
    return request;
  });
});

it.each([false, true])("uses inherited assignment or destination template for additional=%s", async additional => {
  const user = mount(<BkoPanel {...props} canRequest />);
  await user.click(button(/Pengganti dan BKO/));
  await screen.findByRole("option", { name: /Gerbang/ });
  if (additional) await user.selectOptions(screen.getByLabelText(/Jenis BKO/), "additional");
  await user.selectOptions(screen.getByLabelText(/Pos tujuan BKO/), "gate");
  await user.selectOptions(await screen.findByLabelText(additional ? "Template lokasi tujuan" : "Penugasan yang diganti"), additional ? "night" : "duty");
  const candidate = await screen.findByLabelText("Kandidat BKO");
  const body = { ...plan, assignment_id: additional ? null : "duty", replaces_employee_id: additional ? null : "first" };
  expect(api.post).toHaveBeenCalledWith("roster/bko/candidates", body);
  expect(candidate.querySelectorAll("option")[1]).toHaveTextContent("Joko");
  await user.selectOptions(candidate, "cross");
  expect(screen.getByText(/Periksa dampak pada lokasi asal/)).toBeVisible();
  expect(screen.getAllByText(/Potensi lembur 1j 30m/).length).toBeGreaterThan(0);
  await user.click(screen.getByLabelText(/Darurat · Perlu/));
  expect(button("Ajukan BKO")).toBeDisabled();
  await user.type(screen.getByLabelText("Alasan BKO"), "Perlu bantuan");
  await user.click(button("Ajukan BKO"));
  await waitFor(() => expect(api.post).toHaveBeenCalledWith("roster/bko/requests", {
    ...body, emergency: true, kind: additional ? "additional" : "replacement", replacement_employee_id: "cross",
    reason: "Perlu bantuan", idempotency_key: expect.any(String),
  }));
  expect(screen.getByText(/Pengajuan tercatat/)).toBeVisible();
});

it("shows only permitted decision stages and records the post-emergency review without rejection", async () => {
  vi.mocked(api.get).mockResolvedValue([{ ...request, can_decide: false }, { ...request, id: "second", status: "review" }]);
  const user = mount(<BkoPanel {...props} canRequest={false} />);
  await user.click(button(/Pengganti dan BKO/));
  await screen.findByText(/Tinjauan setelah kejadian/);
  expect(screen.queryByLabelText(/Jenis BKO/)).toBeNull();
  expect(screen.queryByText("Tolak")).toBeNull();
  expect(screen.queryByText("Setujui tahap ini")).toBeNull();
  await user.click(button("Catat tinjauan"));
  await user.type(screen.getByLabelText("Alasan keputusan"), "Sudah ditinjau");
  await user.click(button("Konfirmasi · Catat tinjauan"));
  await waitFor(() => expect(api.post).toHaveBeenCalledWith("roster/bko/requests/second/decision",
    { expected_status: "review", approved: true, reason: "Sudah ditinjau" }));
});

it("does not offer a conflicting candidate and clears selection when changing the date", async () => {
  const user = mount(<BkoPanel {...props} canRequest />);
  await user.click(button(/Pengganti dan BKO/));
  await screen.findByRole("option", { name: /Gerbang/ });
  await user.selectOptions(screen.getByLabelText(/Pos tujuan BKO/), "gate");
  await user.selectOptions(await screen.findByLabelText("Penugasan yang diganti"), "duty");
  await user.selectOptions(await screen.findByLabelText("Kandidat BKO"), "cross");
  vi.mocked(api.post).mockResolvedValue([]);
  const date = screen.getByLabelText("Tanggal tugas BKO");
  await user.clear(date);
  await user.type(date, "2027-02-02");
  await user.selectOptions(await screen.findByLabelText("Penugasan yang diganti"), "duty");
  await screen.findByText(/Tidak ada kandidat/);
  expect(screen.queryByText("Ajukan BKO")).toBeNull();
});

it("preserves reserve employees from other calendar pages", async () => {
  const policy = { staffing_targets: [], reserve_employee_ids: ["elsewhere"], require_weekly_limit_approval: false };
  vi.mocked(api.get).mockImplementation(async path => path.includes("/policy/") ? policy : []);
  vi.mocked(api.put).mockResolvedValue(policy);
  const person = { employee_id: "here", employee_number: "001", full_name: "Rina", position_name: null,
    cells: {}, total_minutes: 0, leave_dates: [], warnings: {} };
  const user = mount(<SchedulingAdmin scope="me" office="site" shifts={[]} members={[person]} />);
  await user.click(await screen.findByText(/Cadangan BKO/));
  await user.click(screen.getByLabelText("Rina · 001"));
  await user.click(button("Simpan kebijakan"));
  await waitFor(() => expect(api.put).toHaveBeenCalledWith("shift-matrix/policy/site",
    { ...policy, reserve_employee_ids: ["elsewhere", "here"] }));
});

it("requires both consents and independent authority, keeping the original roster on a new conflict", async () => {
  const base = { requester_name: "Ari", peer_name: "Rini", requester_date: day, peer_date: day,
    requester_shift: "Malam 20:00–04:00 +1", peer_shift: "Pagi", status: "pending_supervisor", can_decide: true };
  vi.mocked(api.get).mockResolvedValue([
    { ...base, id: "peer", status: "pending_peer", peer_date: null, peer_shift: null },
    { ...base, id: "requester", status: "pending_requester" },
    { ...base, id: "own", can_decide: false },
    { ...base, id: "both" },
  ]);
  vi.mocked(api.post).mockResolvedValue({ status: "invalidated", decision_note: "Bentrok baru" });
  const user = mount(<SwapReview scope="me" office="site" week={day} />);
  await user.click(button(/Persetujuan tukar shift/));
  await screen.findByText(/Menunggu pilihan rekan/);
  expect(screen.getByText("Menunggu konfirmasi pengaju")).toBeVisible();
  await user.click(button("Setujui dan terbitkan revisi"));
  expect(button(/Konfirmasi · Setujui/)).toBeDisabled();
  await user.type(screen.getByLabelText("Alasan keputusan"), "Keduanya siap");
  await user.click(button(/Konfirmasi · Setujui/));
  expect(await screen.findByText(/Jadwal lama tetap berlaku/)).toHaveTextContent("Bentrok baru");
  expect(api.post).toHaveBeenCalledWith("shift-matrix/swaps/both/review", { approve: true, note: "Keduanya siap" });
  expect(api.post).toHaveBeenCalledTimes(1);
});

it("lets a duty officer choose a BKO site without needing calendar editing rights", async () => {
  vi.mocked(api.get).mockImplementation(async path => path === "roster/bko/offices"
    ? [{ id: "origin", name: "Utara", timezone: "Asia/Makassar" }] : [request]);
  const user = mount(<BkoOfficeSelector scope="duty" canRequest={false} />);
  await user.click(await screen.findByRole("button", { name: /Pengganti dan BKO/ }));
  await screen.findByText("Setujui tahap ini");
  expect(screen.queryByLabelText(/Jenis BKO/)).toBeNull();
  expect(api.get).toHaveBeenCalledWith("roster/bko/requests", { params: { office_id: "origin" } });
});

it("keeps a one-hour gap when two people cover a single post and never submits without a recipient", async () => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2027-02-01T05:30:00Z"));
  try {
    const fallback = vi.mocked(api.get).getMockImplementation()!;
    const duty = { id: "duty", employee_name: "Siti", employee_id: "first", status: "checked_out",
      planned_start: "2027-02-01T00:00:00Z", planned_end: "2027-02-01T12:00:00Z" };
    let saved = false;
    const relief = { status: "accepted", covered_minutes: 660, gap_minutes: 60, overlap_minutes: 0,
      intervals: [
        { employee_name: "Siti", employee_id: "first", actual_start: duty.planned_start, actual_end: "2027-02-01T05:00:00Z" },
        { employee_name: "Budi", employee_id: "second", actual_start: "2027-02-01T06:00:00Z", actual_end: duty.planned_end },
      ] };
    vi.mocked(api.get).mockImplementation(async (path, options) => {
      if (path === "roster/assignments") return [duty];
      if (path.endsWith("/relief")) return saved ? relief : null;
      if (path === "shift-matrix") return { rows: [{ employee_id: "second", full_name: "Budi", employee_number: "2" }], pages: 1 };
      return fallback(path, options);
    });
    vi.mocked(api.post).mockImplementation(async () => { saved = true; return relief; });
    const user = mount(<BkoPanel {...props} canRequest canRelieve />);
    await user.click(button(/Pengganti dan BKO/));
    await screen.findByRole("option", { name: /Gerbang/ });
    await user.selectOptions(screen.getByLabelText(/Jenis BKO/), "relief");
    await user.selectOptions(screen.getByLabelText(/Pos tujuan BKO/), "gate");
    await user.selectOptions(await screen.findByLabelText("Penugasan yang diganti"), "duty");
    await screen.findByRole("option", { name: /Budi/ });
    await user.type(screen.getByLabelText(/Rencana mulai penerima/), "2027-02-01T13:00");
    await user.type(screen.getByLabelText("Alasan pergantian"), "Petugas perlu pulang");
    expect(button("Ajukan serah terima")).toBeDisabled();
    await user.selectOptions(screen.getByLabelText("Penerima serah terima"), "second");
    await user.click(button("Ajukan serah terima"));
    expect(await screen.findByText(/Kosong 60 menit/)).toHaveTextContent("Terisi 660 menit");
    expect(api.post).toHaveBeenCalledWith("roster/assignments/duty/relief", {
      replacement_employee_id: "second", planned_start: "2027-02-01T06:00:00.000Z", reason: "Petugas perlu pulang",
    });
    expect(screen.getByText(/Siti ·/, { selector: "p" })).toBeVisible();
    expect(screen.getByText(/Budi ·/)).toBeVisible();
  } finally {
    vi.useRealTimers();
  }
});
