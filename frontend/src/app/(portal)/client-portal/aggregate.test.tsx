import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import { AggregatePortal } from "./aggregate";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn() } }));
vi.mock("@/components/dashboard/service-complaints", () => ({
  ServiceComplaints: () => null,
}));

it("filters contracted services, hides private details and removes revoked data", async () => {
  const cache = new QueryClient();
  vi.mocked(api.get)
    .mockResolvedValueOnce({
      organization: { name: "Synthetic-73" },
      summary: { generated_at: "2026-12-31T00:00:00Z" },
      sites: [{ office_id: "a", office_name: "Area" }],
      services: [
        { code: "security", label: "Security" },
        { code: "manpower", label: "Manpower" },
      ],
      service_metrics: [
        {
          service_line: "security",
          need: 2,
          filled: 1,
          shortfall: 1,
          replacement_bko: 0,
          coverage_pct: 50,
          patrol_scan_count_today: 12,
          security_incident_count_today: 3,
        },
        {
          service_line: "manpower",
          need: 0,
          filled: 0,
          coverage_pct: null,
          verified_outputs: 11,
        },
      ],
      on_duty: [{ employee_name: "Private-73", evidence_available: true }],
    })
    .mockRejectedValueOnce(new Error("403"));
  render(
    <QueryClientProvider client={cache}>
      <AggregatePortal driver scope="pilot" />
    </QueryClientProvider>,
  );
  expect(await screen.findByText("50% terpenuhi")).toBeVisible();
  expect(screen.getByText("Portal Driver")).toHaveAttribute(
    "href",
    "/driver/portal",
  );
  expect(screen.queryByText("Private-73")).toBeNull();
  expect(screen.queryByText(/Bukti/)).toBeNull();
  fireEvent.change(screen.getByRole("combobox", { name: /Layanan/ }), {
    target: { value: "manpower" },
  });
  expect(screen.queryByText("50% terpenuhi")).toBeNull();
  expect(screen.getByText(/11 hasil kerja/)).toBeVisible();
  fireEvent.change(screen.getByRole("combobox", { name: /Lokasi/ }), {
    target: { value: "a" },
  });
  expect(await screen.findByRole("alert")).toHaveTextContent("tidak tersedia");
  expect(screen.queryByText("Synthetic-73")).toBeNull();
  expect(screen.queryByText(/11 hasil kerja/)).toBeNull();
  cache.clear();
});
