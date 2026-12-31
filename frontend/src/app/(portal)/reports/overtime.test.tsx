import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import type { PersonalReport, ReportEntry } from "@/lib/api/types";
import { Overtime } from "./operations";

const permissions = vi.hoisted(() => ({
  "reports.personal_detail": true, "reports.approve": true, "reports.payroll": false,
}));
vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({ session: { permissions: { permissions, is_auditor: false } } }),
}));
vi.mock("@/lib/api/client", () => ({ api: { post: vi.fn() } }));

const base: ReportEntry = {
  person: "worker", record_id: "one", office_id: "a", office: "Utara", zone: "Asia/Jakarta", shift: "Malam",
  service_line: "security", date: "2027-02-01", code: "H", start: null, end: null, check_in: null, check_out: null,
  approval: "approved", eligible: true, work: 525, actual: 525, planned: 480, regular: 480, extra: 45, late: 0, early: 0,
  overtime: 45, unapproved: 45, can_request: true,
};
function mount(...entries: ReportEntry[]) {
  const data: PersonalReport = {
    entries, days: [base.date], legend: {}, late_people: 0, repeated: 0,
    people: [{ id: "worker", number: "001", name: "Rina", organization: "Tim", division: null, position: null,
      service: "cleaning", cells: {}, present: 1, late: 0, early: 0, absent: 0, leave: 0, expected: 1,
      repeated: false, rate: 100 }],
  };
  render(<QueryClientProvider client={new QueryClient()}><Overtime data={data} /></QueryClientProvider>);
  return userEvent.setup();
}
beforeEach(() => {
  vi.mocked(api.post).mockReset().mockResolvedValue({});
  permissions["reports.payroll"] = false;
});

it("preserves all 45 eligible minutes and never exposes payroll without access", async () => {
  const user = mount({ ...base, payroll: 999 });
  expect(screen.queryByRole("columnheader", { name: "Payroll" })).toBeNull();
  expect(screen.queryByLabelText(/Tarif simulasi/)).toBeNull();
  expect(screen.queryByText("999")).toBeNull();
  expect(screen.getByLabelText("Menit lembur")).toHaveValue(45);
  await user.click(screen.getByText("Ajukan"));
  await waitFor(() => expect(api.post).toHaveBeenCalledWith("reports/overtime/one", { action: "request", minutes: 45 }));
});

it("keeps actual extra below the threshold separate and excludes overlaps from totals", async () => {
  permissions["reports.payroll"] = true;
  const user = mount(
    { ...base, approved: 30, decision: "approved", requested: 45, payroll: 30, unapproved: 15, can_request: false },
    { ...base, office: "Selatan", office_id: "b", record_id: "two", overtime: 0, unapproved: 0, can_request: false },
    { ...base, record_id: "three", overlap: true, eligible: false, payroll: 45 },
  );
  expect(screen.getByText(/Interval tumpang tindih/)).toBeVisible();
  expect(screen.getByText("Tidak memenuhi kebijakan")).toBeVisible();
  const group = screen.getByLabelText("Tampilan lembur");
  await user.selectOptions(group, "person");
  const values = within(screen.getByRole("row", { name: /Rina/ })).getAllByRole("cell").map(td => td.textContent);
  expect(values).toEqual(["960", "1050", "960", "90", "45", "45", "30", "15", "30"]);
  await user.selectOptions(group, "office");
  expect(screen.getByRole("row", { name: /Selatan/ })).toBeVisible();
  await user.selectOptions(group, "service");
  expect(screen.getByRole("row", { name: /Sekuriti/ })).toBeVisible();
  expect(screen.queryByText("Kebersihan")).toBeNull();
});

it("requires another reviewer, caps approval at requested minutes and resets stale decisions", async () => {
  const user = mount(
    { ...base, decision: "pending", requested: 35, requested_by_me: true, can_decide: false },
    { ...base, record_id: "two", decision: "pending", requested: 25, requested_by_me: false, can_decide: true },
    { ...base, record_id: "three", decision: "approved", requested: 10, approved: 10, stale_decision: true },
  );
  expect(screen.getByText("Perlu pemeriksa lain")).toBeVisible();
  const [approval, repeat] = screen.getAllByLabelText("Menit lembur");
  expect(approval).toHaveValue(25);
  expect(repeat).toHaveValue(45);
  await user.click(screen.getByText("Setujui"));
  await user.click(screen.getByText("Ajukan ulang"));
  expect(api.post).toHaveBeenCalledWith("reports/overtime/two", { action: "approve", minutes: 25 });
  expect(api.post).toHaveBeenCalledWith("reports/overtime/three", { action: "request", minutes: 45 });
});

it("simulates a temporary hourly rate on authorized payroll minutes only", async () => {
  permissions["reports.payroll"] = true;
  const user = mount({ ...base, requested: 45, approved: 30, payroll: 30, decision: "approved", can_request: false },
    { ...base, record_id: "other", decision: "pending", payroll: null, can_request: false });
  const rate = screen.getByLabelText(/Tarif simulasi/);
  await user.type(rate, "85000");
  expect(screen.getByText(/Rp\s*42.500/)).toBeVisible();
  await user.selectOptions(screen.getByLabelText("Tampilan lembur"), "service");
  expect(screen.getByText(/Rp\s*42.500/)).toBeVisible();
  await user.clear(rate);
  expect(screen.queryByText("Simulasi biaya")).toBeNull();
  expect(api.post).not.toHaveBeenCalled();
});
