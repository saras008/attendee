import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import Monitor from "./page";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), post: vi.fn() } }));
beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(api.get).mockResolvedValue({
    clients:[{id:"a", name:"Klien A"}],
    drivers:[{id:"d",name:"Pengemudi Uji",offices:[{id:"s",name:"Pool"}],status:"waiting",
      last_location:{latitude:-6,longitude:107,at:"2030-01-01T01:00:00Z"}}],
    sos:[{id:"signal",driver:"Driver B",status:"open",category:"medical",plate:"B4321",note:"",
      triggered_at:"2030-01-01T02:00:00Z",location:{latitude:-6.1,longitude:107.2,captured_at:"2030-01-01T01:59:00Z"}}],
    contracts:[],orders:[],pending_orders:0,as_of:"2030-01-01T02:00:00Z",
    overtime:[{id:"a",driver:"Driver A",action:"verify",minutes:45,date:"2030-01-01"},
      {id:"b",driver:"Driver B",action:"cutoff_review",minutes:30,date:"2030-01-01",evidence:"Tugas tambahan"}],
    issues:[{id:"t",driver:"Driver A",destination:"Pool",plate:"B123",start_km:100,end_km:120,
      started_at:"2030-01-01T01:00:00Z",ended_at:"2030-01-01T02:00:00Z",flags:["distance"],
      correction:{id:"c",reason:"Salah ketik",proposed:{end_km:112}}}],
  });
  render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}><Monitor/></QueryClientProvider>);
});

it("shows the latest position and sends verification without approval",async()=>{
  const user=userEvent.setup();
  await screen.findByText("Menunggu penumpang");
  expect(screen.getByText(/-6.00000, 107.00000/)).toBeTruthy();
  await user.click(screen.getByRole("button",{name:/Lembur/}));
  expect(screen.queryByText("Setujui untuk penggajian")).toBeNull();
  await user.click(screen.getByText("Verifikasi untuk HR"));
  await waitFor(()=>expect(api.post).toHaveBeenCalledWith("reports/overtime/a",{action:"verify",minutes:45}));
});

it("submits a correction decision against the selected revision",async()=>{
  const user=userEvent.setup();
  await user.click(await screen.findByRole("button",{name:/Pemeriksaan/}));
  await user.selectOptions(screen.getByLabelText("Keputusan"),"reject");
  await user.type(screen.getByLabelText("Catatan pemeriksa"),"Foto tidak sesuai");
  await user.click(screen.getByText("Simpan keputusan koreksi"));
  await waitFor(()=>expect(api.post).toHaveBeenCalledWith("driver/trips/t/review",
    {action:"reject",note:"Foto tidak sesuai",correction_id:"c"}));
});

it("keeps the latest SOS visible when changing tabs",async()=>{
  const user=userEvent.setup();
  await user.click(await screen.findByRole("button",{name:/Lembur/}));
  expect(screen.getByText(/SOS · Driver B · Darurat medis/)).toBeTruthy();
  expect(screen.getByText(/GPS -6.1, 107.2/)).toBeTruthy();
  await user.click(screen.getByText("Tanggapi SOS"));
  await waitFor(()=>expect(api.post).toHaveBeenCalledWith("driver/sos/signal/acknowledge",{}));
});

it("filters the monitor and warns about active SOS outside the selected client", async () => {
  const user = userEvent.setup();
  const option = await screen.findByRole("option", { name: "Klien A" });
  vi.mocked(api.get).mockResolvedValueOnce({
    clients: [{ id: "a", name: "Klien A" }], other_sos_count: 1,
    drivers: [], sos: [], orders: [], issues: [], contracts: [], overtime: [], pending_orders: 0,
    as_of: "2030-01-01T02:00:00Z",
  });
  await user.selectOptions(screen.getByLabelText("Klien"), option);
  expect(await screen.findByText(/1 SOS aktif di luar filter/)).toBeInTheDocument();
  expect(api.get).toHaveBeenCalledWith("driver/monitor", { params: { client_id: "a" } });
  expect(screen.queryByText("Pengemudi Uji")).toBeNull();
  await user.click(screen.getByRole("button", { name: "Lihat semua klien" }));
  expect(await screen.findByText("Pengemudi Uji")).toBeInTheDocument();
});

it("requires evidence for cutoff review and keeps the requested minutes", async () => {
  const user = userEvent.setup();
  await user.click(await screen.findByRole("button", {name:/Lembur/}));
  expect(screen.getByText(/Tugas tambahan/)).toBeVisible();
  const submit = screen.getByText("Teruskan ke supervisor");
  await user.click(submit);
  expect(api.post).not.toHaveBeenCalled();
  await user.type(screen.getByLabelText("Bukti dan hasil tinjauan HR"), "Bukti cocok");
  await user.click(submit);
  expect(api.post).toHaveBeenCalledWith("reports/overtime/b",
    {action:"cutoff_review", minutes:30, reason:"Bukti cocok"});
});
