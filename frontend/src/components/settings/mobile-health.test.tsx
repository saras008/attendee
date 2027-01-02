import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import { MobileHealth } from "./mobile-health";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn() } }));

it("isolates unavailable sources and clears previous tenant metrics on selection", async () => {
  const client = new QueryClient();
  const user = userEvent.setup();
  const stamp = { checked_at: "2026-01-02T00:00:00Z", reported_at: null };
  const scopes = { platform: "Platform", "organization:one": "Satu", "organization:two": "Dua" };
  vi.mocked(api.get).mockImplementation(async (path: string) => {
    if (path.endsWith("/incidents")) return { ...stamp, groups: path.includes("/one/") ? [{
      site:"Utara", service:"security", alerts:[{title:"Antrean melebihi satu jam", severity:2}],
      queues:[{ticket:"opaque",last_attempt_at:stamp.checked_at,error_category:"receipt",state:"requested",pending:3, contact:stamp.checked_at, oldest_at:null}],
    }] : [] };
    if (path.endsWith("/devices")) throw new Error("unavailable");
    if (path.endsWith("/sync")) return {
      ...stamp, failed: path.includes("/one/") ? 7 : 2, partial: 0, manual_pending: 1,
      oldest_at: "2026-01-01T23:00:00Z", local_queue: null,
    };
    return { ...stamp, accepted: 0, total: 0, sites: [], success_percent: null, unclassified: 0 };
  });
  render(<QueryClientProvider client={client}>
    <MobileHealth actor="actor" scopes={scopes} />
  </QueryClientProvider>);
  expect(await screen.findByText("7 batch gagal")).toBeTruthy();
  expect(await screen.findByRole("alert")).toHaveTextContent("Sumber tidak tersedia");
  expect(screen.getByText("Tertua · 60 menit")).toBeTruthy();
  expect(await screen.findByText(/SEV-2/)).toBeTruthy();
  expect(screen.getByText(/Konfirmasi belum diterima/)).toBeTruthy();
  expect(screen.getByText(/Menunggu perangkat/)).toBeTruthy();
  expect(screen.queryByText("Minta sinkronisasi ulang")).toBeNull();
  expect(screen.queryByText("0%")).toBeNull();
  expect(screen.queryByText("Platform")).toBeNull();
  await user.selectOptions(screen.getByRole("combobox"), "organization:two");
  expect(await screen.findByText("2 batch gagal")).toBeTruthy();
  expect(screen.queryByText("7 batch gagal")).toBeNull();
  expect(screen.queryByText(/SEV-2/)).toBeNull();
  expect(screen.queryByText("0 aktif")).toBeNull();
});

it("shows measured sessions and drops diagnostics on organization change", async () => {
  const stamp = { checked_at: "2027-01-01T12:00:00Z", reported_at: null };
  vi.mocked(api.get).mockImplementation(async (path: string) => {
    if (!path.endsWith("/devices")) throw new Error("unavailable");
    const measured = path.includes("/one/");
    return { ...stamp, active: 4, versions: {}, crash_free_percent: measured ? 99.5 : null,
      diagnostics: measured ? { start: "2027-01-01T10:00:00Z", end: stamp.checked_at,
        reported_at: stamp.checked_at, measured: 200, sessions: 201 } : null };
  });
  render(<QueryClientProvider client={new QueryClient()}>
    <MobileHealth actor="viewer" scopes={{ "organization:one": "Satu", "organization:two": "Dua" }} />
  </QueryClientProvider>);
  expect(await screen.findByText("Sesi bebas crash · 99,5%")).toBeTruthy();
  expect(screen.getByText(/200 dari 201 sesi terukur/)).toBeTruthy();
  expect(screen.getByText(/Kontak diagnostik terlama/)).toBeTruthy();
  await userEvent.setup().selectOptions(screen.getByRole("combobox"), "organization:two");
  expect(await screen.findByText("Sesi bebas crash · Tidak tersedia")).toBeTruthy();
  expect(screen.queryByText(/Cakupan pilot/)).toBeNull();
});
