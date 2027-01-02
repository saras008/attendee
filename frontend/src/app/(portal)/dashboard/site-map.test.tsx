import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { api } from "@/lib/api/client";
import type { Summary } from "./model";
import { clusterSites, siteSummary } from "./site-map";
import { SiteOverview } from "./site-overview";
import { siteStatusFor } from "./site-status";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn() } }));

const site = { id: "a", name: "Utara", status: "tanpa_shift_aktif", latitude: -6.2, longitude: 106.8,
  filled: 0, need: 0, shortfall: 0 };
const sites = [site, { ...site, id: "b", name: "Selatan", latitude: -6.21, status: "insiden_kritis" }];
const data = { snapshot_date: "2026-12-01", site_attendance: [site, { ...sites[1], latitude: null }],
  employment: [] } as unknown as Summary;

it("clusters by zoom with critical first and keeps unavailable separate from no active shift", () => {
  expect(clusterSites(sites, () => ({ x: 11, y: 8 }))[0].map((s) => s.id)).toEqual(["b", "a"]);
  expect(clusterSites(sites, (pin) => ({ x: pin.latitude * 10000, y: 8 }))).toHaveLength(2);
  expect(siteStatusFor("tanpa_shift_aktif").color).toBe("#ffffff");
  expect(siteSummary({ ...site, status: "unknown" })).toEqual("Data tidak tersedia");
});

it("keeps the critical alert and list usable when coverage or coordinates fail", () => {
  const choose = vi.fn();
  render(<SiteOverview data={data} selectedId="" onSelect={choose} unavailable criticalSites={["b"]} />);
  expect(screen.getByText(/1 lokasi tanpa koordinat/)).toBeVisible();
  expect(screen.getAllByText("Data tidak tersedia").length).toBeGreaterThan(1);
  expect(screen.getAllByText("Insiden kritis").length).toBeGreaterThan(1);
  expect(screen.queryByText(/0\/0 terisi/)).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Selatan" }));
  expect(choose).toHaveBeenCalledWith("b");
});

it("cancels the old digest scope and isolates a failed source from the location list", async () => {
  const client = new QueryClient();
  const view = (id: string) => (
    <QueryClientProvider client={client}>
      <SiteOverview data={data} selectedId={id} scopeKey={[id]} onSelect={vi.fn()} />
    </QueryClientProvider>
  );
  const old = Promise.withResolvers<unknown>();
  vi.mocked(api.get).mockReturnValueOnce(old.promise).mockRejectedValueOnce(new Error("offline"));
  const { rerender } = render(view("a"));
  fireEvent.click(screen.getByText("Ringkasan per shift"));
  await waitFor(() => expect(api.get).toHaveBeenCalledTimes(1));
  const signal = vi.mocked(api.get).mock.calls[0][1]?.signal;
  rerender(view("b"));
  expect(await screen.findByRole("alert")).toHaveTextContent("Ringkasan shift tidak tersedia");
  expect(signal?.aborted).toBe(true);
  await act(async () => old.resolve([{ office_name: "Lama" }]));
  expect(screen.queryByText(/Lama/)).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Selatan" })).toBeVisible();
});

it("keeps the duty date and local checkpoint date distinct on an overnight digest", async () => {
  vi.mocked(api.get).mockResolvedValueOnce([{
    id: "checkpoint", office_name: "Timur", service_line: "security", phase: "end", duty_date: "2026-12-01",
    timezone: "Asia/Jayapura", starts_at: "2026-12-01T13:00:00Z", ends_at: "2026-12-01T21:00:00Z",
    due_at: "2026-12-01T21:00:00Z", generated_at: "2026-12-01T21:00:01Z",
    metrics: { filled: 3, need: 4, shortfall: 1, present: 3, active_cases: 1, sos: 0, handovers: 1,
      pending_handovers: 2, pending_review: 1, scans: 5, incidents: 0 },
  }]);
  render(<QueryClientProvider client={new QueryClient()}>
    <SiteOverview data={data} selectedId="a" scopeKey={["a"]} onSelect={vi.fn()} />
  </QueryClientProvider>);
  fireEvent.click(screen.getByText("Ringkasan per shift"));
  expect(await screen.findByText(/Akhir shift · Timur/)).toBeVisible();
  expect(screen.getByText(/Tanggal bertugas 1 Des/)).toBeVisible();
  expect(screen.getByText(/2 Des · 06.00/)).toBeVisible();
  expect(screen.getByText(/2 serah terima tertunda/)).toBeVisible();
});
