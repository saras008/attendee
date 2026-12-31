import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import { stepUp } from "@/lib/auth/passkeys";
import { MobileSettings } from "./mobile-settings";

vi.mock("@/lib/api/client", () => ({api:{get:vi.fn(),post:vi.fn()}}));
vi.mock("@/lib/auth/passkeys", () => ({stepUp:vi.fn()}));

it("invalidates stale simulations and applies the reviewed restore with MFA",async()=>{
  const user = userEvent.setup();
  const effective = {leave:{value:false,source:"platform",version:1}};
  vi.mocked(api.get).mockResolvedValue({base:2,values:{leave:false},effective,history:[]});
  vi.mocked(api.post).mockResolvedValue({fingerprint:"digest",before:{leave:false},after:{},effective,
    impact:{employees:5,offices:2,assignments:4}});
  render(<QueryClientProvider client={new QueryClient()}>
    <MobileSettings actor="one" scope="organization:test" />
  </QueryClientProvider>);
  await screen.findByText(/Nonaktif · Platform/);
  await user.type(screen.getByLabelText("Alasan perubahan"),"Uji");
  await user.click(screen.getByText("Simulasikan pemulihan bawaan"));
  await screen.findByText(/5 petugas/);
  await user.selectOptions(screen.getByLabelText("Cuti"),"true");
  expect(screen.queryByText("Verifikasi dan terapkan")).toBeNull();
  await user.click(screen.getByText("Simulasikan pemulihan bawaan"));
  await user.click(await screen.findByText("Verifikasi dan terapkan"));
  await waitFor(()=>expect(api.post).toHaveBeenLastCalledWith("/admin/mobile-config/apply",
    {scope:"organization:test",base:2,restore:0,reason:"Uji",fingerprint:"digest"}));
  expect(stepUp).toHaveBeenCalledOnce();
});

it("previews the selected Android rollout with build codes as strings", async()=>{
  const user = userEvent.setup();
  vi.mocked(api.get).mockResolvedValue({base:0,values:{},effective:{},history:[]});
  vi.mocked(api.post).mockResolvedValue({fingerprint:"trial",before:{},after:{latest_build:"42",rollout_percent:"5"},effective:{},
    impact:{employees:5,offices:2,assignments:4}});
  render(<QueryClientProvider client={new QueryClient()}>
    <MobileSettings actor="admin" scope="platform" />
  </QueryClientProvider>);
  await user.type(await screen.findByLabelText("Build terbaru"),"42");
  await user.selectOptions(screen.getByLabelText("Persentase peluncuran"),"5");
  await user.type(screen.getByLabelText("Alasan perubahan"),"Pilot");
  await user.click(screen.getByRole("button",{name:/Simulasikan perubahan/i}));
  await waitFor(()=>expect(api.post).toHaveBeenLastCalledWith("/admin/mobile-config/preview",
    {scope:"platform",base:0,reason:"Pilot",values:{latest_build:"42",rollout_percent:"5"}}));
});

it("keeps branding and site contacts separate when switching scope", async()=>{
  const user=userEvent.setup();
  vi.mocked(api.get).mockResolvedValue({base:0,values:{},effective:{},history:[]});
  const client=new QueryClient();
  const view=(scope:string)=><QueryClientProvider client={client}><MobileSettings actor="one" scope={scope}/></QueryClientProvider>;
  const {rerender}=render(view("organization:one"));
  await user.type(await screen.findByLabelText("Nomor HR"),"+62123");
  expect(screen.queryByLabelText("Bantuan operasional")).toBeNull();
  rerender(view("office:one:two"));
  await screen.findByLabelText("Bantuan operasional");
  expect(screen.queryByDisplayValue("+62123")).toBeNull();
  expect(screen.queryByLabelText("Nomor HR")).toBeNull();
});
