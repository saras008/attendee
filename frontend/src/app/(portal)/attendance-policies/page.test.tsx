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
      permissions: {
        is_super_admin: false,
        organization_id: "org-1",
        roles: ["hr_admin"],
        permissions: { "employees.write": true },
      } as unknown as PermissionsPayload,
    },
  }),
}));

import AttendancePoliciesPage from "./page";

const policy = {
  id: "p-1",
  organization_id: "org-1",
  office_id: null,
  name: "Kebijakan Default",
  code: "DEFAULT",
  geofence_required: true,
  biometric_required: false,
  liveness_required: false,
  geofence_radius_meters: 100,
  allowed_early_checkin_minutes: 120,
  allowed_late_checkin_minutes: 120,
  grace_period_minutes: 10,
  allow_offline_submission: true,
  require_hr_approval: false,
  require_supervisor_approval: false,
  overtime_enabled: false,
  overtime_minimum_minutes: 30,
  maximum_daily_work_minutes: 720,
  allow_multiple_breaks: false,
  maximum_break_minutes: 60,
  timezone: "Asia/Jakarta",
  effective_from: "2026-12-08",
  effective_until: "2027-12-08",
  status: "active",
};

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <AttendancePoliciesPage />
      </ToastProvider>
    </QueryClientProvider>,
  );
}

describe("AttendancePoliciesPage", () => {
  beforeEach(() => {
    apiGet.mockReset();
    apiPost.mockReset();
    apiPatch.mockReset();
    apiGet.mockImplementation((path: string) => {
      if (path === "offices") {
        return Promise.resolve({
          items: [{ id: "office-1", name: "GRM HQ" }], total: 1, page: 1, page_size: 100, pages: 1,
        });
      }
      if (path === "admin/attendance-policies") {
        return Promise.resolve({ items: [policy], total: 1, page: 1, page_size: 100, pages: 1 });
      }
      return Promise.resolve([]);
    });
    apiPost.mockResolvedValue(policy);
    apiPatch.mockResolvedValue(policy);
  });

  it("shows policies loaded from the backend", async () => {
    renderPage();
    expect(await screen.findByText("Kebijakan Default")).toBeInTheDocument();
    expect(apiGet).toHaveBeenCalledWith(
      "admin/attendance-policies",
      expect.objectContaining({ params: expect.objectContaining({ page: 1, page_size: 100 }) }),
    );
  });

  it("creates an organization-wide policy", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Kebijakan Default");

    await user.click(screen.getByRole("button", { name: /Buat Kebijakan/i }));
    await user.type(screen.getByLabelText("Kode"), "BARU");
    await user.type(screen.getByLabelText("Nama"), "Kebijakan Baru");
    await user.click(screen.getByRole("button", { name: "Simpan Kebijakan" }));

    await waitFor(() =>
      expect(apiPost).toHaveBeenCalledWith(
        "admin/attendance-policies",
        expect.objectContaining({ code: "BARU", office_id: null, geofence_required: true }),
        expect.objectContaining({ params: { organization_id: "org-1" } }),
      ),
    );
  });
});
