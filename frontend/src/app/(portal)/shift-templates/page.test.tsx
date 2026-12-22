import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "@/lib/api/client";

import ShiftTemplatesPage from "./page";

const toast = vi.hoisted(() => vi.fn());

vi.mock("@/components/ui/toast", () => ({ useToast: () => ({ toast }) }));
vi.mock("@/lib/api/client", () => ({
  api: { get: vi.fn(), post: vi.fn(), patch: vi.fn() },
  ApiError: class extends Error {},
}));

const shift = {
  id: "shift-1",
  organization_id: "org-1",
  name: "Shift Pagi",
  code: "P",
  start_time: "07:00:00",
  end_time: "15:00:00",
  crosses_midnight: false,
  break_duration_minutes: 60,
  grace_period_minutes: 15,
  status: "active",
  assigned_employee_count: 3,
  created_at: "2026-12-08T00:00:00Z",
  updated_at: "2026-12-08T00:00:00Z",
};

function response(items: typeof shift[]) {
  return { items, total: items.length, page: 1, page_size: 100, pages: 1 };
}

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ShiftTemplatesPage />
    </QueryClientProvider>,
  );
}

describe("ShiftTemplatesPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.get).mockResolvedValue(response([shift]));
    vi.mocked(api.post).mockResolvedValue(shift);
    vi.mocked(api.patch).mockResolvedValue({ ...shift, name: "Shift Pagi Baru" });
  });

  it("loads shifts from the backend instead of the static prototype", async () => {
    renderPage();

    expect(await screen.findByText("Shift Pagi")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Shift" })).toBeInTheDocument();
    expect(api.get).toHaveBeenCalledWith(
      "admin/shifts",
      expect.objectContaining({ params: expect.objectContaining({ page: 1, page_size: 100 }) }),
    );
    expect(screen.queryByText(/bukan data produksi/i)).not.toBeInTheDocument();
  });

  it("filters shifts through the API search parameter", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Shift Pagi");

    await user.type(screen.getByRole("searchbox", { name: "Cari shift" }), "pagi");

    await waitFor(() =>
      expect(api.get).toHaveBeenCalledWith(
        "admin/shifts",
        expect.objectContaining({ params: expect.objectContaining({ search: "pagi" }) }),
      ),
    );
  });

  it("creates a shift through the API and closes the dialog", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Shift Pagi");

    await user.click(screen.getByRole("button", { name: "Buat Shift" }));
    await user.type(screen.getByLabelText("Kode"), "S");
    await user.type(screen.getByLabelText("Nama shift"), "Shift Siang");
    await user.click(screen.getByRole("button", { name: "Simpan Shift" }));

    await waitFor(() =>
      expect(api.post).toHaveBeenCalledWith("admin/shifts", {
        code: "S",
        name: "Shift Siang",
        start_time: "07:00",
        end_time: "15:00",
        crosses_midnight: false,
        break_duration_minutes: 60,
        grace_period_minutes: 15,
        status: "active",
      }),
    );
    expect(toast).toHaveBeenCalledWith(expect.objectContaining({ variant: "success" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("updates an existing shift through the API", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Shift Pagi");

    await user.click(screen.getByRole("button", { name: "Ubah" }));
    const nameInput = screen.getByLabelText("Nama shift");
    await user.clear(nameInput);
    await user.type(nameInput, "Shift Pagi Baru");
    await user.click(screen.getByRole("button", { name: "Simpan Shift" }));

    await waitFor(() =>
      expect(api.patch).toHaveBeenCalledWith(
        "admin/shifts/shift-1",
        expect.objectContaining({ name: "Shift Pagi Baru" }),
      ),
    );
  });

  it("shows an empty state with a create action when no shifts exist", async () => {
    vi.mocked(api.get).mockResolvedValue(response([]));
    renderPage();

    expect(await screen.findByText("Belum ada shift")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Buat Shift" }).length).toBeGreaterThan(0);
  });
});
