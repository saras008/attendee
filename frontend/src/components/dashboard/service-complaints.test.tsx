import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import { ServiceComplaints } from "./service-complaints";

vi.mock("@/lib/api/client",()=>({api:{get:vi.fn(),post:vi.fn()}}));
vi.mock("@/hooks/use-session",()=>({useSession:()=>({
  session:{permissions:{roles:["client_viewer"],release_features:{client_portal:true,client_complaints:true}}}
})}));

const sample=(name:string)=>({
  contracts:{id:name},items:[{
    id:"case",contract_id:"id",status:"closed",priority:"high",category:"quality",
    actions:["accept"],history:[{action:"verify",at:"2026-12-01T00:00:00Z",
      note:"internal",evidence:"private",response:"Ditangani"}],
  }],
});

it("shows only public responses and ignores old requests after changing sites",async()=>{
  const cache=new QueryClient();
  let finish!:(v:unknown)=>void;
  vi.mocked(api.get).mockImplementationOnce(()=>new Promise(resolve=>{finish=resolve;}))
    .mockResolvedValueOnce(sample("Kantor B")).mockRejectedValueOnce(new Error("offline"));
  const panel=(officeId:string)=><QueryClientProvider client={cache}>
    <ServiceComplaints scopeKey={["viewer"]} officeId={officeId}/>
  </QueryClientProvider>;
  const view=render(panel("A"));
  const open=()=>fireEvent.click(screen.getByText("Pengaduan layanan"));
  open();
  await waitFor(()=>expect(api.get).toHaveBeenCalledTimes(1));
  view.rerender(panel("B"));
  open();
  fireEvent.click(await screen.findByText(/Kantor B/));
  await act(async()=>finish(sample("Kantor A")));
  expect(screen.queryByText(/Kantor A/)).toBeNull();
  expect(screen.queryByText(/internal|private|Terima/)).toBeNull();
  expect(screen.getByText(/Ditangani/)).toBeInTheDocument();
  view.rerender(panel("C"));
  open();
  expect(await screen.findByRole("alert")).toHaveTextContent("Pengaduan tidak tersedia");
  expect(screen.queryByText(/Kantor B/)).toBeNull();
});
