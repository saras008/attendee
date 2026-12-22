import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import PatrolMonitoringPage from "./page";

const { get } = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("@/lib/api/client", () => ({ api: { get } }));
vi.mock("@/hooks/use-session", () => ({ useSession: () => ({ session: { permissions: { roles: ["hr_admin"] } } }) }));
vi.mock("@/components/shared/entity-pickers", () => ({
  OfficePicker: ({ value, onChange }: { value: string; onChange: (value: string) => void }) =>
    <select aria-label="Lokasi Monitoring" value={value} onChange={(event) => onChange(event.target.value)}>
      <option value="">Semua lokasi</option><option value="site-a">Lokasi A</option>
    </select>,
}));

it("applies location and shift to the board, incidents, scan duty date and summary", async () => {
  get.mockImplementation(async (path: string) => {
    if (path === "guard/monitoring/rounds") return { rounds: [], shifts: [{ id: "night", name: "Malam" }] };
    if (path === "guard/monitoring/summary") return { trend: [], sites: [] };
    return { items: [], total: 0, pages: 0 };
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><PatrolMonitoringPage /></QueryClientProvider>);
  const user = userEvent.setup();
  await user.selectOptions(screen.getByLabelText("Lokasi Monitoring"), "site-a");
  await screen.findByRole("option", { name: "Malam" });
  await user.selectOptions(screen.getByLabelText("Shift"), "night");
  await waitFor(() => {
    const scoped = expect.objectContaining({ office_id: "site-a", shift_id: "night" });
    expect(get).toHaveBeenCalledWith("guard/monitoring/rounds", { params: scoped });
    expect(get).toHaveBeenCalledWith("guard/monitoring/summary", { params: scoped });
    expect(get).toHaveBeenCalledWith("guard/scans", { params: expect.objectContaining({
      office_id: "site-a", shift_id: "night", duty_basis: true, finding_status: "incident",
    }) });
    expect(get).toHaveBeenCalledWith("guard/scans", { params: expect.objectContaining({
      office_id: "site-a", shift_id: "night", duty_basis: true, page_size: 20,
    }) });
  });
});
