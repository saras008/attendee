import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { PermissionsPayload } from "@/lib/api/types";

const apiGet = vi.fn();
vi.mock("@/lib/api/client", () => ({
  api: { get: (...args: unknown[]) => apiGet(...args) },
  ApiError: class extends Error {},
}));

const sessionRoles = vi.hoisted(() => ({ value: ["super_admin"] as string[] }));
vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({
    session: {
      user: { id: "u1", full_name: "Admin" },
      permissions: { roles: sessionRoles.value } as unknown as PermissionsPayload,
    },
  }),
}));

import ReportsPage from "./page";

const overview = {
  summary: {
    generated_at: "2026-12-11T01:00:00Z",
    site_count: 2,
    on_duty_count: 8,
    expected_count: 10,
    late_count: 1,
    incident_count: 1,
  },
  services: [
    { code: "security", label: "Security" },
    { code: "cleaning", label: "Cleaning" },
  ],
  service_metrics: [
    {
      service_line: "security",
      scheduled_count: 5,
      on_duty_count: 4,
      late_count: 1,
      patrol_scan_count_today: 6,
      cleaning_checklist_submission_count_today: 0,
      cleaning_open_issue_count: 0,
      security_incident_count_today: 1,
    },
  ],
  sites: [
    { office_id: "office-1", office_name: "Griya Resik Mandiri HQ", service_lines: ["security"] },
    { office_id: "office-2", office_name: "Gudang Timur", service_lines: ["cleaning"] },
  ],
  on_duty: [
    {
      employee_id: "emp-1",
      employee_name: "Security Satu",
      employee_code: "GRM-SEC-001",
      service_line: "security",
      post_name: "Pos Utama",
      office_id: "office-1",
      office_name: "Griya Resik Mandiri HQ",
      check_in_at: "2026-12-11T00:07:00Z",
      status: "present",
      late: false,
      evidence_available: true,
    },
  ],
  roster: [],
  patrol_logs: [
    {
      id: "scan-1",
      time: "2026-12-11T01:15:00Z",
      office_id: "office-1",
      office_name: "Griya Resik Mandiri HQ",
      location: "Gate Depan",
      status: "normal",
      detail: "Checkpoint Gate Depan",
      resolution: null,
    },
  ],
};

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ReportsPage />
    </QueryClientProvider>,
  );
}

describe("Monitoring Operasional page", () => {
  beforeEach(() => {
    sessionRoles.value = ["super_admin"];
    apiGet.mockReset();
    apiGet.mockResolvedValue(overview);
  });

  it("renders real backend data instead of the illustrative template", async () => {
    renderPage();

    expect(await screen.findByText("Security Satu")).toBeInTheDocument();
    expect(screen.getByText("Gate Depan")).toBeInTheDocument();
    expect(screen.queryByText(/bukan data produksi/i)).not.toBeInTheDocument();
    expect(apiGet).toHaveBeenCalledWith("/client-portal/overview");
  });

  it("computes KPIs from the real summary", async () => {
    renderPage();

    expect(await screen.findByText("80%")).toBeInTheDocument();
    expect(screen.getByText("8 / 10")).toBeInTheDocument();
    expect(screen.getByText("1 keterlambatan")).toBeInTheDocument();
  });

  it("shows only the HR view for an HR user", async () => {
    sessionRoles.value = ["hr_admin"];
    renderPage();

    expect(await screen.findByText("Security Satu")).toBeInTheDocument();
    expect(screen.queryByRole("tablist", { name: "Pilih Peran Monitoring" })).not.toBeInTheDocument();
    expect(screen.queryByText("Gate Depan")).not.toBeInTheDocument();
  });

  it("filters real rows by site", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Security Satu");

    await user.selectOptions(
      screen.getByRole("combobox", { name: "Pilih Site" }),
      "office-2",
    );

    expect(screen.queryByText("Security Satu")).not.toBeInTheDocument();
  });

  it("filters rows by service division", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Security Satu");

    await user.selectOptions(
      screen.getByRole("combobox", { name: "Filter lini layanan" }),
      "cleaning",
    );

    expect(screen.queryByText("Security Satu")).not.toBeInTheDocument();
    expect(screen.queryByText("Gate Depan")).not.toBeInTheDocument();
  });

  it("does not infer an employee service line from the site contract", async () => {
    const user = userEvent.setup();
    apiGet.mockResolvedValue({
      ...overview,
      on_duty: [{ ...overview.on_duty[0], service_line: null }],
    });
    renderPage();
    await screen.findByText("Security Satu");

    await user.selectOptions(
      screen.getByRole("combobox", { name: "Pilih Site" }),
      "office-1",
    );
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Filter lini layanan" }),
      "security",
    );

    expect(screen.queryByText("Security Satu")).not.toBeInTheDocument();
  });

  it("combines site and division filters", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Security Satu");

    await user.selectOptions(
      screen.getByRole("combobox", { name: "Pilih Site" }),
      "office-1",
    );
    await user.selectOptions(
      screen.getByRole("combobox", { name: "Filter lini layanan" }),
      "cleaning",
    );

    expect(screen.queryByText("Security Satu")).not.toBeInTheDocument();
    expect(screen.queryByText("Gate Depan")).not.toBeInTheDocument();
    expect(screen.getByText(/Menampilkan 0 dari/)).toBeInTheDocument();
  });

  it("opens a detail dialog for a real row", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Security Satu");

    await user.click(screen.getByRole("button", { name: "Detail Security Satu" }));
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("Pos Utama")).toBeInTheDocument();
  });
});
