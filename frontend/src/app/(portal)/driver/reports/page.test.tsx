import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { api, apiDownload } from "@/lib/api/client";
import DriverReports from "./page";

vi.mock("@/lib/api/client", () => ({ api: {get: vi.fn(), post: vi.fn()}, apiDownload: vi.fn() }));

afterEach(() => {
  vi.restoreAllMocks();
  vi.clearAllMocks();
});

function show(client: boolean, can_export: boolean) {
  vi.mocked(api.get).mockResolvedValue({
    client, can_export, reports: {attendance:"Kehadiran", logbook:"Perjalanan"},
    title:"Rekap", columns:["Lokasi", "Hadir"], rows:[["Pool Utama", 4]], totals:{Hadir:4},
    options:{office_id:{pool:"Pool Utama"}},
  });
  render(<QueryClientProvider client={new QueryClient()}><DriverReports /></QueryClientProvider>);
}

it("membatasi pilihan klien dan memakai filter layar saat ekspor", async () => {
  const user = userEvent.setup();
  vi.mocked(api.post).mockResolvedValueOnce({action:"totp"}).mockResolvedValueOnce({verified:true});
  vi.spyOn(window, "prompt").mockReturnValue("000000");
  show(true, true);
  expect(await screen.findByText(/termasuk standby tanpa perjalanan/)).toBeVisible();
  expect(screen.queryByRole("option", {name:"Lembur"})).toBeNull();
  await user.selectOptions(screen.getByLabelText(/^Lokasi/), "pool");
  await user.click(await screen.findByRole("button", {name:"PDF"}));
  expect(api.post).toHaveBeenCalledTimes(2);
  expect(apiDownload).toHaveBeenCalledWith("driver/reports/attendance",
    expect.objectContaining({office_id:"pool", fmt:"pdf"}), expect.stringMatching(/\.pdf$/));
});

it("menyembunyikan kedua tombol ekspor untuk akses baca saja", async () => {
  show(false, false);
  expect(await screen.findByRole("cell", {name:"Pool Utama"})).toBeVisible();
  expect(screen.queryByRole("button", {name:/Excel|PDF/})).toBeNull();
});

it("menolak unduhan saat verifikasi gagal", async () => {
  vi.mocked(api.post).mockResolvedValueOnce({action:"totp"}).mockResolvedValueOnce({verified:false});
  vi.spyOn(window, "prompt").mockReturnValue("000000");
  show(true,true);
  await userEvent.click(await screen.findByRole("button", {name:"PDF"}));
  expect(await screen.findByText(/Ekspor gagal/)).toBeVisible();
  expect(apiDownload).not.toHaveBeenCalled();
});
