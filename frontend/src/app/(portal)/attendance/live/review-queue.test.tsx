import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import { ReviewQueue } from "./review-queue";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), post: vi.fn() } }));

const record = {
  id: "record-1", employee_id: "worker", employee_name: "Petugas Uji", attendance_date: "2020-12-13",
  office_timezone: "Asia/Makassar", can_decide: true, review_version: "record-v1",
};
const request = {
  ...record, id: "correction-1", attendance_record_id: record.id, requires_hr: true,
  submitted_by_me: false, review_version: "correction-v1", reason: "Jam salah", evidence: "Laporan uji",
  original_check_in: "2020-12-13T08:00:00+08:00", original_check_out: "2020-12-13T15:00:00+08:00",
  actual_check_out: "2020-12-13T16:00:00+08:00", status: "pending",
};
let pending: typeof record[];
let changes: typeof request[];

function open() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}>
    <ReviewQueue initialRecord={null} scope="test" close={vi.fn()} employeeId="reviewer" canCorrect />
  </QueryClientProvider>);
}

describe("Antrean tinjauan kehadiran", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    pending = [record];
    changes = [request];
    vi.mocked(api.get).mockImplementation(async (url, options) => {
      const page = Number(options?.params?.page);
      if (url === "attendance/approvals/pending") {
        return { items: pending, pages: 6, total: 101, page, page_size: 20 } as never;
      }
      if (url === "attendance/time-corrections") return { items: changes, pages: 1 } as never;
      throw new Error("Unexpected request");
    });
  });

  it("paginates across the full approval queue and asks for clarification with a version", async () => {
    open();
    fireEvent.click(await screen.findByRole("button", { name: "Berikutnya" }));
    expect(await screen.findByText(/Halaman 2 dari 6/)).toBeVisible();
    expect(api.get).toHaveBeenCalledWith("attendance/approvals/pending", {
      params: expect.objectContaining({ page: 2, page_size: 20 }),
    });
    fireEvent.click(screen.getByText("Minta kelengkapan"));
    expect(screen.getByRole("alert")).toHaveTextContent("minimal 5 karakter");
    fireEvent.change(screen.getByLabelText("Catatan peninjau"), { target: { value: "Lengkapi alasan" } });
    fireEvent.click(screen.getByText("Minta kelengkapan"));
    expect(api.post).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText("Konfirmasi keputusan"));
    expect(await screen.findByText(/Kelengkapan diminta/)).toBeVisible();
    expect(api.post).toHaveBeenCalledWith("attendance/records/record-1/clarification", {
      comments: "Lengkapi alasan", review_version: "record-v1",
    });
  });

  it("sends the record decision only after explicit confirmation and requires a rejection reason", async () => {
    open();
    vi.mocked(api.post).mockImplementation(async () => {
      pending = [];
      return { id: record.id, approval_status: "rejected" } as never;
    });
    fireEvent.click(await screen.findByText("Tolak"));
    expect(screen.getByRole("alert")).toHaveTextContent("Alasan penolakan wajib diisi");
    fireEvent.change(screen.getByLabelText("Catatan peninjau"), { target: { value: "Data bertentangan" } });
    fireEvent.click(screen.getByText("Tolak"));
    expect(api.post).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText("Konfirmasi keputusan"));
    expect(await screen.findByText("Keputusan tersimpan.")).toBeVisible();
    expect(api.post).toHaveBeenCalledWith("attendance/records/record-1/review", {
      decision: "reject", comments: "Data bertentangan", review_version: "record-v1",
    });
    expect(screen.queryByText("Tolak")).toBeNull();
  });

  it("blocks self-review and only shows actions for authorized revisions", async () => {
    pending = [{ ...record, employee_id: "reviewer" }];
    changes = [{ ...request, submitted_by_me: true }, { ...request, id: "correction-2", can_decide: false }];
    open();
    expect(await screen.findByText(/memutuskan pengajuan sendiri/)).toBeVisible();
    expect(screen.queryByText("Setujui")).toBeNull();
    fireEvent.click(screen.getByText("Koreksi waktu"));
    const rows = await screen.findAllByRole("article");
    expect(rows).toHaveLength(2);
    expect(within(rows[0]).getByText(/memutuskan pengajuan sendiri/)).toBeVisible();
    expect(within(rows[1]).getByText(/Memerlukan keputusan HR/)).toBeVisible();
    expect(screen.queryByText("Setujui")).toBeNull();
    expect(api.post).not.toHaveBeenCalled();
  });

  it("uses the proposal version, suppresses repeated confirmation and reloads after a conflict", async () => {
    open();
    fireEvent.click(screen.getByText("Koreksi waktu"));
    expect(await screen.findByText(/Pulang semula.*15[.:]00/)).toBeVisible();
    expect(screen.getByText(/Usulan pulang.*16[.:]00/)).toBeVisible();
    vi.mocked(api.post).mockImplementation(async () => {
      changes = [];
      throw Object.assign(new Error("Conflict"), { status: 409 });
    });
    fireEvent.click(screen.getByText("Setujui"));
    const confirm = screen.getByText("Konfirmasi keputusan");
    fireEvent.click(confirm);
    fireEvent.click(confirm);
    expect(await screen.findByText(/versi terbaru/)).toBeVisible();
    await waitFor(() => expect(screen.queryByText("Setujui")).toBeNull());
    expect(api.post).toHaveBeenCalledTimes(1);
    expect(api.post).toHaveBeenCalledWith("attendance/time-corrections/correction-1/review", {
      decision: "approve", comments: null, review_version: "correction-v1",
    });
  });
});
