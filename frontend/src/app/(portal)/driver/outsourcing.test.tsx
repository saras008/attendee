import {QueryClient,QueryClientProvider} from "@tanstack/react-query";
import {render,screen} from "@testing-library/react";
import {expect,it,vi} from "vitest";
import {api} from "@/lib/api/client";
import Outsourcing from "./outsourcing";
import {ContractFiles} from "./files";

vi.mock("@/lib/api/client",()=>({api:{get:vi.fn()}}));

it("shows vacancies and prevents an unsafe activation",async()=>{
  vi.mocked(api.get).mockResolvedValueOnce({can_activate:true,enabled:false,today:"2027-01-01",
    blockers:["Selesaikan absensi aktif."],contracts:[{id:"a",name:"Klien A",start:"2027-01-01",filled:8,
    terms:{positions:10},supervisors:{},version:1}]});
  render(<QueryClientProvider client={new QueryClient()}><Outsourcing root="driver/organizations/example" reload={vi.fn()}/></QueryClientProvider>);
  expect(await screen.findByText(/2 posisi kosong/)).toBeInTheDocument();
  expect(screen.getByRole("button",{name:"Aktifkan outsourcing"})).toBeDisabled();
});

it("shows the locked timesheet without actions for a viewer",async()=>{
  vi.mocked(api.get).mockResolvedValueOnce({role:"viewer",enabled_kinds:["timesheet"],contracts:[{id:"a",name:"Klien A"}],files:[
    {id:"1",state:"locked",contract:"a",version:4,kind:"timesheet",actions:[],data:{rows:[],end:"2027-01-31"}}]});
  render(<QueryClientProvider client={new QueryClient()}><ContractFiles drivers={[]}/></QueryClientProvider>);
  expect(await screen.findByText(/Terkunci/)).toBeInTheDocument();
  expect(screen.queryByText("Buat draf timesheet")).toBeNull();
  expect(screen.queryByText("Konfirmasi dan kunci")).toBeNull();
});

it("keeps occupancy distinct from attendance and marks a missing source",async()=>{
  const policy = {positions:10};
  const base = {name:"Klien A",start:"2027-01-01",terms:policy,supervisors:{},version:1,filled:9};
  vi.mocked(api.get).mockResolvedValueOnce({can_activate:false,enabled:true,today:"2027-01-01",
    blockers:[],contracts:[
      {...base,id:"c",metrics:{vacant:1,present:8,scheduled:9,on_leave:1,replacement_needed:1,ending_in_30_days:0,awaiting_pic:0}},
      {...base,id:"d",name:"Klien B",metrics:null},
    ]});
  render(<QueryClientProvider client={new QueryClient()}><Outsourcing root="driver/organizations/org" reload={vi.fn()}/></QueryClientProvider>);
  expect(await screen.findAllByText(/9 ditempatkan · 10 dibutuhkan · 1 posisi kosong/)).toHaveLength(2);
  expect(screen.getByText(/8 hadir · 1 izin · 1 perlu pengganti/)).toBeInTheDocument();
  expect(screen.getByText("Indikator harian belum tersedia")).toBeInTheDocument();
});
