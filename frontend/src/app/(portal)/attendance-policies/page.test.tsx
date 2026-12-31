import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "@/components/ui/toast";
import { api } from "@/lib/api/client";
import Page from "./page";
import Editor from "./editor/page";
import { root } from "./policy";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(),
  useRouter: () => ({ push: vi.fn() }),
}));
vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), post: vi.fn(), delete: vi.fn() } }));
vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({ session: { permissions: { organization_id: "org", roles: ["hr_admin"] } } }),
}));

const defaults = {
  geofence_required: true,
  geofence_radius_meters: 100,
  biometric_required: true,
  liveness_required: true,
  grace_period_minutes: 10,
};
const item = {
  id: "base",
  series_id: "a",
  code: "BASE",
  name: "Kebijakan dasar",
  version: 1,
  state: "active",
  rules: defaults,
  effective_from: "2026-01-01",
  created_at: "2026-01-01",
  last_day: null,
  approval_status: "approved",
};
const catalog = {
  today: "2026-01-02",
  manage: true,
  offices: [{ id: "s", name: "Lokasi A" }],
  positions: [],
  defaults,
  items: [
    item,
    {
      ...item,
      id: "other",
      series_id: "b",
      office_id: "s",
      name: "Patroli",
      code: "PAT",
      state: "draft",
      approval_status: "not_submitted",
    },
  ],
};
const effective = {
  rules: defaults,
  sources: { geofence_radius_meters: { scope: "organization", code: "BASE", version: 1 } },
};
function view(component = <Page />) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <ToastProvider>{component}</ToastProvider>
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

describe("Kebijakan Absensi", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(api.get).mockResolvedValue(catalog);
    vi.mocked(api.post).mockImplementation(async (path) =>
      path.endsWith("impact")
        ? {
            before: effective,
            after: effective,
            parent: effective,
            risks: [],
            conflicts: [],
            offices: ["Lokasi A"],
            employees: 2,
            shifts: 4,
          }
        : item,
    );
  });
  it("requires confirmation and sends the reviewed revision for independent approval", async () => {
    vi.mocked(api.get).mockImplementation(async (path) =>
      path.endsWith("/review")
        ? {
            before: effective,
            after: effective,
            risks: ["Radius diperbesar"],
            conflicts: ["PAT"],
            offices: ["Lokasi A"],
            employees: 2,
            shifts: 4,
            review_id: "revision",
          }
        : catalog,
    );
    const user = view();
    await user.click(await screen.findByRole("button", { name: "Aksi PAT v1" }));
    await user.click(await screen.findByText("Tinjau penerbitan"));
    const submit = await screen.findByRole("button", { name: "Ajukan persetujuan" });
    expect(submit).toBeDisabled();
    await user.click(screen.getByLabelText(/Saya sudah meninjau/));
    expect(submit).toBeDisabled();
    await user.click(screen.getByLabelText(/Akhiri versi sebelumnya/));
    await user.click(submit);
    await waitFor(() =>
      expect(api.post).toHaveBeenCalledWith(
        root + "/versions/other/decision",
        expect.objectContaining({ action: "submit", review_id: "revision", replace: true }),
      ),
    );
  });
  it("deletes an eligible multi-version draft series with a required reason", async () => {
    const draft = catalog.items[1];
    vi.mocked(api.get).mockResolvedValue({
      ...catalog,
      items: [
        item,
        { ...draft, id: "draft-1", series_id: "c", code: "MULTI", version: 1, historical: true },
        { ...draft, id: "draft-2", series_id: "c", code: "MULTI", version: 2, historical: false },
      ],
    });
    vi.mocked(api.delete).mockResolvedValue(undefined);
    const user = view();
    await user.click(await screen.findByRole("button", { name: "Aksi MULTI v2" }));
    expect(screen.queryByText("Hapus draf")).not.toBeInTheDocument();
    await user.click(await screen.findByText("Hapus kebijakan"));
    const confirm = screen.getByRole("button", { name: "Hapus kebijakan" });
    expect(confirm).toBeDisabled();
    await user.type(screen.getByLabelText("Alasan penghapusan"), "Draf usang");
    expect(confirm).toBeEnabled();
    await user.click(confirm);
    await waitFor(() =>
      expect(api.delete).toHaveBeenCalledWith(root + "/series/c", {
        params: { reason: "Draf usang" },
      }),
    );
  });
  it("filters the current list and opens the separate editor", async () => {
    const user = view();
    await screen.findByText("Kebijakan dasar");
    expect(screen.getByRole("link", { name: "Buat Kebijakan" })).toHaveAttribute(
      "href",
      "/attendance-policies/editor",
    );
    await user.click(screen.getByRole("button", { name: /Aktif/ }));
    expect(screen.queryByText("Patroli")).not.toBeInTheDocument();
    await user.click(screen.getByText("Atur ulang"));
    await user.type(screen.getByLabelText("Cari kebijakan"), "pat");
    expect(screen.getByText("Patroli")).toBeVisible();
    expect(screen.queryByText("Kebijakan dasar")).not.toBeInTheDocument();
  });
  it("saves inherited rules as omissions and preserves explicit zero", async () => {
    const user = view(<Editor />);
    await user.type(await screen.findByLabelText("Kode"), "site");
    await user.type(screen.getByLabelText("Nama"), "Site");
    await user.type(screen.getByLabelText("Alasan perubahan"), "Uji lokasi");
    await user.selectOptions(screen.getByLabelText("Cakupan"), "office");
    await user.selectOptions(screen.getByLabelText("Lokasi kerja"), "s");
    await user.click(screen.getByText("Lanjut"));
    expect(await screen.findByText(/Organisasi · BASE/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: /Waktu & shift/ }));
    await user.selectOptions(screen.getByLabelText("Sumber Toleransi keterlambatan"), "custom");
    const input = screen.getByLabelText("Toleransi keterlambatan");
    await user.clear(input);
    await user.type(input, "0");
    await user.click(screen.getByRole("button", { name: /Tinjau kebijakan/ }));
    await screen.findByText("Shift mendatang");
    await user.click(screen.getAllByRole("button", { name: "Simpan Draf" })[0]);
    await waitFor(() =>
      expect(api.post).toHaveBeenCalledWith(
        root + "/drafts",
        expect.objectContaining({ code: "SITE", office_id: "s", rules: { grace_period_minutes: 0 } }),
      ),
    );
  });
  it("shows a read-only simulation for supervisors", async () => {
    vi.mocked(api.get)
      .mockResolvedValueOnce({ ...catalog, manage: false, items: [item] })
      .mockResolvedValue([
        {
          id: "shift",
          employee_id: "emp",
          name: "Petugas",
          start: "2026-01-02T08:00",
          end: "2026-01-02T16:00",
        },
      ]);
    vi.mocked(api.post).mockResolvedValue({
      ...effective,
      verdict: "Sesuai",
      reasons: [],
      windows: ["08:00", "10:00", "18:00"],
      timezone: "Asia/Jakarta",
    });
    const user = view();
    await user.click(await screen.findByText("Simulasi"));
    expect(screen.queryByText("Buat Kebijakan")).not.toBeInTheDocument();
    expect(screen.queryByText("Riwayat Perubahan")).not.toBeInTheDocument();
    await user.click(await screen.findByText("Jalankan simulasi"));
    expect(await screen.findByText("Sesuai")).toBeVisible();
    expect(api.post).toHaveBeenCalledWith(
      root + "/simulate",
      expect.objectContaining({ assignment_id: "shift", distance: 0 }),
    );
  });
});
