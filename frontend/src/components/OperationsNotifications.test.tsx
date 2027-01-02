import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { apiRequest } from "@/lib/api/client";
import { OperationsNotifications } from "./OperationsNotifications";

vi.mock("@/lib/api/client", () => ({ apiRequest: vi.fn(), ApiError: class extends Error {} }));
const failure = { can_configure: true, more: false, items: [{
  id: "message", reference: "ABCDEF12", kind: "case", channel: "push", state: "failed", reason: "no_device",
  attempts: 1, created_at: "2032-02-01T12:00:00Z", retry: true,
}] };
const empty = { items: [], can_configure: false, more: false };
const view = (client: QueryClient, officeId: string) =>
  <QueryClientProvider client={client}><OperationsNotifications officeId={officeId} scopeKey={["actor"]} /></QueryClientProvider>;

it("isolates channel settings failure from actionable delivery failures", async () => {
  const user = userEvent.setup();
  vi.mocked(apiRequest).mockResolvedValueOnce(failure).mockRejectedValueOnce(new Error("unavailable"))
    .mockResolvedValueOnce({ state: "queued" }).mockResolvedValueOnce(empty);
  render(view(new QueryClient(), "site"));
  await user.click(await screen.findByText("Atur kanal"));
  expect(await screen.findByRole("alert")).toHaveTextContent("Pengaturan tidak tersedia");
  expect(screen.getByText(/Perangkat tidak tersedia/)).toBeVisible();
  await user.click(screen.getByText("Ulangi pengiriman"));
  expect(await screen.findByText("Belum ada notifikasi.")).toBeVisible();
  expect(apiRequest).toHaveBeenCalledWith("admin/dashboard/notifications/message/retry", {
    method: "POST", params: { office_id: "site" },
  });
});

it("drops late results when the site changes", async () => {
  vi.mocked(apiRequest).mockClear();
  let answer!: (data: unknown) => void;
  const pending = new Promise(resolve => { answer = resolve; });
  vi.mocked(apiRequest).mockReturnValueOnce(pending).mockResolvedValueOnce(empty);
  const client = new QueryClient();
  const result = render(view(client, "old"));
  await waitFor(() => expect(apiRequest).toHaveBeenCalledTimes(1));
  result.rerender(view(client, "new"));
  expect(await screen.findByText("Belum ada notifikasi.")).toBeVisible();
  answer(failure);
  await pending;
  expect(screen.queryByText("Atur kanal")).toBeNull();
  expect(screen.queryByText(/Perangkat tidak tersedia/)).toBeNull();
});

it("submits only digest recipients approved for this site and channel version", async () => {
  const user = userEvent.setup();
  const settings = { rules: {}, people: [{ name: "Petugas A", id: "a", digest: true }, { name: "Petugas B", id: "b", digest: false }] };
  vi.mocked(apiRequest).mockResolvedValueOnce(failure).mockResolvedValueOnce(settings)
    .mockResolvedValueOnce({}).mockResolvedValueOnce(settings);
  render(view(new QueryClient(), "site"));
  await user.click(await screen.findByText("Atur kanal"));
  await user.click(await screen.findByText("Izinkan rekap shift"));
  expect(screen.queryByText("Petugas B")).toBeNull();
  await user.click(screen.getByText("Petugas A"));
  await user.click(screen.getByText("Simpan Email"));
  expect(await screen.findByText("Pengaturan tersimpan.")).toBeVisible();
  expect(apiRequest).toHaveBeenCalledWith("admin/dashboard/notifications/channels/email", {
    method: "PUT", params: { office_id: "site" }, json: { version: 0, enabled: true, recipients: ["a"] },
  });
});
