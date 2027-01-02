import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import { SosSignal } from "./sos-signal";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn() } }));

it("displays an SOS from the next isolated poll without fetching attendance", async () => {
  vi.useFakeTimers();
  const client = new QueryClient();
  const now = new Date().toISOString();
  const get = vi.mocked(api.get);
  get.mockResolvedValueOnce({ active: 0, checked_at: now })
    .mockResolvedValueOnce({ active: 1, latest_received_at: now, checked_at: now })
    .mockRejectedValueOnce(new Error("offline"));
  const view = render(<QueryClientProvider client={client}>
    <SosSignal scopeKey={["office"]} params={{office_id:"office"}} zone="UTC"
      formatter={new Intl.DateTimeFormat("id-ID", { timeZone:"UTC" })} />
  </QueryClientProvider>);
  try {
    await act(async () => { await vi.advanceTimersByTimeAsync(100); });
    expect(screen.queryByText(/1 SOS aktif/)).toBeNull();
    await act(async () => { await vi.advanceTimersByTimeAsync(3100); });
    expect(screen.getByText(/1 SOS aktif/)).toBeTruthy();
    expect(get).toHaveBeenCalledTimes(2);
    expect(get).toHaveBeenLastCalledWith("admin/dashboard/sos", expect.objectContaining({params:{office_id:"office"}}));
    await act(async () => { await vi.advanceTimersByTimeAsync(3100); });
    expect(screen.getByText(/Pembaruan SOS terhenti/)).toBeTruthy();
    expect(screen.getByText(/1 SOS aktif/)).toBeTruthy();
  } finally {
    view.unmount();
    client.clear();
    vi.useRealTimers();
  }
});

it("plays once for each new SOS only after the operator opts in", async () => {
  const start = vi.fn();
  const close = vi.fn();
  vi.stubGlobal("AudioContext", class {
    state = "running";
    currentTime = 0;
    resume = async () => {};
    close = close;
    createOscillator = () => ({ frequency: { value: 0 }, connect: (node: unknown) => node, start, stop: vi.fn() });
    createGain = () => ({ connect: vi.fn(), gain: { setValueAtTime: vi.fn(), exponentialRampToValueAtTime: vi.fn() } });
  });
  const client = new QueryClient();
  const stamp = "2027-01-02T02:00:00Z";
  const signal = { active: 1, latest_received_at: stamp, checked_at: stamp };
  vi.mocked(api.get).mockResolvedValue(signal);
  const view = render(<QueryClientProvider client={client}>
    <SosSignal scopeKey={["site"]} params={{}} zone="UTC" formatter={new Intl.DateTimeFormat("id-ID")} />
  </QueryClientProvider>);
  try {
    await screen.findByText(/1 SOS aktif/);
    expect(start).not.toHaveBeenCalled();
    await act(async () => screen.getByRole("button", { name: /Suara SOS/ }).click());
    expect(start).toHaveBeenCalledTimes(1);
    await act(async () => { await client.refetchQueries(); });
    expect(start).toHaveBeenCalledTimes(1);
    vi.mocked(api.get).mockResolvedValue({ ...signal, active: 2, latest_received_at: "2027-01-02T02:01:00Z" });
    await act(async () => { await client.refetchQueries(); });
    await screen.findByText(/2 SOS aktif/);
    expect(start).toHaveBeenCalledTimes(2);
  } finally {
    view.unmount();
    client.clear();
    vi.unstubAllGlobals();
  }
  expect(close).toHaveBeenCalledOnce();
});
