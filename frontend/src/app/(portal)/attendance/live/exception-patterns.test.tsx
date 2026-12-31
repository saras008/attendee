import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import { ExceptionPatterns } from "./exception-patterns";
const access = vi.hoisted(() => ({ roles: ["supervisor"] }));
vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({ session: { permissions: access } }),
}));
vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn() } }));
const filters = {
  date_from: "2031-01-01",
  date_to: "2031-01-31",
  office_id: "lokasi",
};
function mount(role = "supervisor") {
  access.roles = [role];
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ExceptionPatterns filters={filters} />
    </QueryClientProvider>,
  );
}
it("tidak memuat data personel tanpa kewenangan", () => {
  mount("employee");
  expect(screen.queryByText("Pola pengecualian")).toBeNull();
});
it("membedakan gangguan teknis dari risiko dan menerapkan ambang lokal", async () => {
  vi.mocked(api.get)
    .mockResolvedValueOnce({
      items: [
        {
          office_id: "lokasi",
          office_name: "Pos",
          category: "gps",
          label: "GPS",
          risk: "medium",
          urgency: "technical",
          reason: "Periksa perangkat",
          occurrences: 4,
          affected_people: 3,
          repeated_people: 0,
          site_pattern: true,
        },
      ],
    })
    .mockResolvedValueOnce({ items: [] });
  mount();
  fireEvent.click(screen.getByText("Pola pengecualian"));
  await screen.findByText("Periksa gangguan teknis");
  screen.getByText("Risiko Sedang");
  screen.getByText("Pola lokasi");
  fireEvent.change(screen.getByLabelText("Ambang per lokasi"), {
    target: { value: "5" },
  });
  fireEvent.click(screen.getByText("Terapkan ambang"));
  await screen.findByText(/Tidak ada pengecualian/);
  expect(api.get).toHaveBeenLastCalledWith("attendance/exception-patterns", {
    params: { ...filters, site_threshold: 5, person_threshold: 3 },
  });
});
it("mengizinkan pemuatan ulang setelah gangguan", async () => {
  vi.mocked(api.get)
    .mockRejectedValueOnce(new Error("503"))
    .mockResolvedValueOnce({ items: [] });
  mount();
  fireEvent.click(screen.getByText("Pola pengecualian"));
  await screen.findByRole("alert");
  fireEvent.click(screen.getByText("Coba lagi"));
  await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
});
it("menghitung hari bertugas melintasi tahun tanpa pergeseran zona", async () => {
  vi.mocked(api.get).mockResolvedValue({ items: [] });
  access.roles = ["supervisor"];
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ExceptionPatterns filters={{ ...filters, date_to: filters.date_from }} />
    </QueryClientProvider>,
  );
  fireEvent.click(screen.getByText("Pola pengecualian"));
  fireEvent.change(screen.getByLabelText("Rentang pemeriksaan"), {
    target: { value: "7" },
  });
  await waitFor(() =>
    expect(api.get).toHaveBeenLastCalledWith("attendance/exception-patterns", {
      params: expect.objectContaining({
        date_from: "2030-12-26",
        date_to: "2031-01-01",
      }),
    }),
  );
});
