import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import { stepUp } from "@/lib/auth/passkeys";
import { SupportDesk } from "./support-desk";

vi.mock("@/lib/api/client",()=>({api:{get:vi.fn(),post:vi.fn()}}));
vi.mock("@/lib/auth/passkeys",()=>({stepUp:vi.fn()}));
const ticket = {id:"one",number:"MB-01",revision:1,status:"new",category:"sync",priority:"normal",
  next:["assigned"],can_reply:false,updated_at:"2026-12-31T01:00:00Z",history:[]};
beforeEach(()=>vi.resetAllMocks());

function open(queue=false) {
  vi.mocked(api.get).mockImplementation(async (url,options)=>{
    if (url.endsWith("/access")) return {queue};
    if (url.endsWith("/one")) return ticket;
    return options?.params?.queue ? [ticket] : [];
  });
  render(<QueryClientProvider client={new QueryClient()}><SupportDesk actor="one"/></QueryClientProvider>);
  return userEvent.setup();
}

it("retries the same report without a second request id", async()=>{
  const user=open();
  vi.mocked(api.post).mockRejectedValueOnce(new Error("timeout")).mockResolvedValue(ticket);
  await user.type(await screen.findByLabelText("Pesan"),"Jadwal hilang");
  expect(screen.queryByText("Antrean penanganan")).toBeNull();
  await user.click(screen.getByText("Kirim laporan"));
  await screen.findByRole("alert");
  await user.click(screen.getByText("Kirim laporan"));
  await waitFor(()=>expect(api.post).toHaveBeenCalledTimes(2));
  const calls=vi.mocked(api.post).mock.calls;
  expect(calls[0][1]).toEqual(calls[1][1]);
  expect(calls[0][1]).toMatchObject({request_id:expect.any(String),message:"Jadwal hilang"});
  expect(stepUp).not.toHaveBeenCalled();
});

it("offers only allowed transitions and verifies the handler",async()=>{
  const user=open(true);
  vi.mocked(api.post).mockResolvedValue(ticket);
  await user.click(await screen.findByText("Antrean penanganan"));
  await user.click(await screen.findByText("MB-01"));
  await user.type(await screen.findByLabelText("Pesan"),"Saya periksa");
  expect(screen.queryByText("Balas")).toBeNull();
  expect(screen.queryByText("Ubah ke Selesai")).toBeNull();
  await user.click(screen.getByText("Ambil tiket"));
  await waitFor(()=>expect(api.post).toHaveBeenCalledWith("/support/tickets/one/status",
    expect.objectContaining({revision:1,status:"assigned"}),{params:{queue:true}}));
  expect(stepUp).toHaveBeenCalledOnce();
});
