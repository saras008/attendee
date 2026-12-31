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
