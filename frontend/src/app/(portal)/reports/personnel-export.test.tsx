import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { PersonnelExport, periodRange } from "./personnel-export";

const post = vi.hoisted(() => vi.fn());
const save = vi.hoisted(() => vi.fn());
vi.mock("./shared", () => ({ useReportScope: () => ["test"] }));
vi.mock("@/lib/api/client", () => ({
  api: {
    get: async (path: string) =>
      path.endsWith("history")
        ? []
        : [
            {
              id: "abc",
              number: "NIK001",
              name: "Contoh",
              organization: "Demo",
            },
          ],
    post,
  },
  saveBlob: save,
}));

it("uses Monday weeks, leap days and elapsed calendar days", () => {
  const today = "2024-03-03";
  expect(periodRange("Mingguan", today, today)).toEqual(["2024-02-26", today]);
  expect(periodRange("Bulanan", today, today)).toEqual(["2024-03-01", today]);
  expect(periodRange("Bulanan", today, today, -1)).toEqual([
    "2024-02-01",
    "2024-02-29",
  ]);
  expect(periodRange("Harian", today, today, -1)).toEqual([
    "2024-03-02",
    "2024-03-02",
  ]);
});

it("downloads the previewed person and location using the selected format", async () => {
  const user = userEvent.setup();
  post.mockImplementation(async (path: string) =>
    path.endsWith("preview")
      ? { count: 1, present: 2, expected: 3, late: 1, absent: 1, kind: "pdf" }
      : new Blob(["pdf"], { type: "application/pdf" }),
  );
  render(
    <QueryClientProvider client={new QueryClient()}>
      <PersonnelExport
        filters={{
          officeId: "site",
          organizationId: "org",
          dateFrom: "",
          dateTo: "",
          attendanceStatus: "",
          groupBy: "day",
        }}
      />
    </QueryClientProvider>,
  );
  await user.click(screen.getByText("Ekspor per Personel"));
  await user.type(screen.getByLabelText("Cari nama atau NIK"), "001");
  await user.click(await screen.findByText(/Contoh · NIK001/));
  await user.click(screen.getByLabelText("PDF"));
  await screen.findByText(/Hadir 2/);
  await user.click(screen.getByText("Unduh Laporan"));
  await waitFor(() => expect(save).toHaveBeenCalled());
  expect(post).toHaveBeenCalledWith(
    "reports/files/personnel/export",
    expect.objectContaining({
      employee_ids: ["abc"],
      office_id: "site",
      organization_id: "org",
      kind: "pdf",
    }),
    { asBlob: true },
  );
});

it("queues all personnel for a 93-day custom range", async () => {
  const user = userEvent.setup();
  post.mockImplementation(async (path: string) =>
    path.endsWith("preview")
      ? {
          count: 2,
          present: 10,
          expected: 10,
          late: 1,
          absent: 0,
          kind: "xlsx",
        }
      : { state: "queued" },
  );
  render(
    <QueryClientProvider client={new QueryClient()}>
      <PersonnelExport
        filters={{
          officeId: "",
          organizationId: "",
          dateFrom: "",
          dateTo: "",
          attendanceStatus: "",
          groupBy: "day",
        }}
      />
    </QueryClientProvider>,
  );
  await user.click(screen.getByText("Ekspor per Personel"));
  await user.click(screen.getByText("Kustom"));
  fireEvent.change(screen.getByLabelText("Mulai"), {
    target: { value: "2024-01-01" },
  });
  fireEvent.change(screen.getByLabelText("Sampai"), {
    target: { value: "2024-04-02" },
  });
  await user.click(screen.getByLabelText(/Semua personel/));
  await screen.findByText(/2 personel · 93 hari/);
  await user.click(screen.getByText("Masukkan ke antrean"));
  await screen.findByText(/Laporan masuk antrean/);
  expect(post).toHaveBeenCalledWith(
    "reports/files/personnel/export",
    expect.objectContaining({
      employee_ids: undefined,
      date_from: "2024-01-01",
      date_to: "2024-04-02",
    }),
  );
});
