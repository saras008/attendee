import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import { QualificationPanel } from "./qualification-panel";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), post: vi.fn(), delete: vi.fn() } }));

it("shows expiry and limits the post selector to the chosen site", async () => {
  vi.mocked(api.get).mockResolvedValue({
    day:"2031-03-25",service:"security",offices:[{id:"site",name:"Utara"}],
    posts:[{id:"a",office_id:"site",name:"Gerbang"},{id:"b",office_id:"other",name:"Kantor lain"}],
    documents:[{code:"SIM",id:null,state:"expiring",days:6,expires_on:"2031-03-31"}],rules:[],
  });
  render(<QueryClientProvider client={new QueryClient()}>
    <QualificationPanel employeeId="one" scope="hr"/>
  </QueryClientProvider>);
  expect(await screen.findByText(/6 hari lagi/)).toBeVisible();
  expect(screen.queryByText("Cabut bukti")).toBeNull();
  fireEvent.click(screen.getByText("Atur persyaratan layanan"));
  fireEvent.change(screen.getByLabelText("Kode persyaratan"),{target:{value:"SIM"}});
  fireEvent.change(screen.getByLabelText(/Lingkup lokasi/),{target:{value:"site"}});
  expect(screen.queryByText("Kantor lain")).toBeNull();
  fireEvent.change(screen.getByLabelText(/Lingkup pos/),{target:{value:"a"}});
  fireEvent.change(screen.getByLabelText(/Jenis/),{target:{value:"required"}});
  fireEvent.click(screen.getByText("Simpan aturan layanan"));
  await waitFor(()=>expect(api.post).toHaveBeenCalledWith("employees/one/qualifications/rules", {
    code:"SIM",mandatory:true,office_id:"site",post_id:"a",reminders:[90,60,30,14,7],
  }));
});
