import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import Page from "./page";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), put: vi.fn(), post: vi.fn() } }));
const orgs = [{id:"one", name:"Contoh A", driver_enabled:true}, {id:"two", name:"Contoh B", driver_enabled:false}];
const registry = {
  today:"2032-01-01", settings:{version:2, accepted_classes:{Mobil:["A"]}, categories:["Direksi"], location:{mode:"free"},
    normal_minutes:480, overtime_minutes:30, trip_minutes:300, max_distance_km:500},
  vehicles:[{id:"v", plate:"B123XX", kind:"Mobil", version:1, status:"active"}],
  drivers:[{id:"e", full_name:"Pengemudi Contoh", days_left:7, version:1}],
  clients:[], offices:[],
};
beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(api.get).mockImplementation(async path => path.endsWith("organizations") ? orgs : path.endsWith("transfers") ? [] : registry);
  render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}><Page/></QueryClientProvider>);
});

it("keeps registry data separate when changing organization", async () => {
  const user = userEvent.setup();
  await screen.findByText("B123XX");
  await user.selectOptions(screen.getByLabelText("Organisasi"), "two");
  expect(screen.queryByText("B123XX")).toBeNull();
  expect(screen.getByText(/belum aktif untuk Contoh B/)).toBeInTheDocument();
  expect(api.put).not.toHaveBeenCalled();
});

it("shows warnings without requesting confidential documents", async () => {
  const user = userEvent.setup();
  await user.click(await screen.findByText(/SIM pengemudi ·/));
  expect(screen.getByText(/tersisa paling lama/)).toBeInTheDocument();
  expect(api.get).toHaveBeenCalledTimes(2);
});

it("submits a versioned policy with classes and normalized categories", async () => {
  const user = userEvent.setup();
  await user.click(await screen.findByText("Pengaturan HR"));
  await user.click(screen.getByRole("button",{name:"Simpan"}));
  await waitFor(() => expect(api.put).toHaveBeenCalledWith("driver/organizations/one/settings",
    expect.objectContaining({version:2, accepted_classes:{Mobil:["A"]}, categories:["Direksi"]})));
});

it("requires a transfer preview before confirmation", async () => {
  const user = userEvent.setup();
  await screen.findByText("B123XX");
  vi.mocked(api.get).mockResolvedValueOnce([{id:"e", full_name:"Pengemudi Contoh", employee_number:"E001"}]);
  vi.mocked(api.post).mockResolvedValue({count:1, currently_busy:["e"], effective_date:"2032-01-02"});
  await user.click(screen.getByText("Perpindahan"));
  await user.click(await screen.findByRole("checkbox"));
  fireEvent.change(screen.getByLabelText("Tanggal efektif"), {target:{value:"2032-01-02"}});
  await user.click(screen.getByText(/Pratinjau perpindahan/));
  await screen.findByText("Masih bertugas");
  expect(api.post).toHaveBeenCalledWith("driver/organizations/one/transfers",expect.objectContaining({confirm:false}));
  expect(api.post).toHaveBeenCalledTimes(1);
  await user.click(screen.getByText("Konfirmasi perpindahan"));
  expect(api.post).toHaveBeenLastCalledWith("driver/organizations/one/transfers",expect.objectContaining({confirm:true}));
});

it("checks a vehicle without opening license photos", async () => {
  const user = userEvent.setup();
  await user.click(await screen.findByText(/SIM pengemudi ·/));
  await user.click(screen.getByText("Cek kendaraan"));
  vi.mocked(api.get).mockResolvedValueOnce({eligible:false, reason:"Golongan SIM tidak sesuai"});
  await user.click(screen.getByRole("button", {name:"Periksa"}));
  await screen.findByText("Golongan SIM tidak sesuai");
  expect(api.get).toHaveBeenLastCalledWith("driver/organizations/one/eligibility/e/v");
});
