import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import Page from "./page";
import { root } from "./policy";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), post: vi.fn() } }));
vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({ session: { permissions: { organization_id: "org", user_id: "admin", roles: ["hr_admin"] } } }),
}));

const path = "admin/attendance-emergency-policies";
const rule = {
  id: "request-1", office_id: "east", submitted_by_me: false,
  starts_at: "2099-01-01T14:00:00Z", ends_at: "2099-01-02T14:00:00Z",
  extra_minutes: 120, reason: "Gangguan jaringan", evidence: "Laporan uji 001", status: "pending",
};
let manage: boolean;
let rules: typeof rule[];
async function open() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><Page /></QueryClientProvider>);
  await screen.findByRole("button", { name: "Daftar Kebijakan" });
  if (!manage) return;
  fireEvent.click(screen.getByRole("button", { name: "Kebijakan Darurat" }));
  fireEvent.change(screen.getByLabelText("Lokasi terdampak"), { target: { value: "east" } });
  await screen.findByRole("button", { name: "Ajukan perpanjangan" });
}

function enter(label: string | RegExp, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

describe("Kebijakan darurat", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    manage = true;
    rules = [];
    vi.mocked(api.get).mockImplementation(async url => {
      if (url === root + "/catalog") return {
        viewer_id: "admin", manage, today: "2099-01-01", items: [], defaults: {}, positions: [],
        offices: [
          { id: "east", name: "Timur", timezone: "Asia/Jayapura", status: "active" },
          { id: "west", name: "Barat", timezone: "Asia/Jakarta", status: "inactive" },
          { id: "unknown", name: "Tidak dikenal", timezone: "unknown", status: "active" },
        ],
      } as never;
      if (url === path) return rules as never;
      return [] as never;
    });
  });

  it("hides management for read-only staff and makes no emergency request", async () => {
    manage = false;
    await open();
    expect(screen.queryByRole("button", { name: "Kebijakan Darurat" })).toBeNull();
    expect(vi.mocked(api.get).mock.calls.some(([url]) => url === path)).toBe(false);
  });

  it("validates period, extra minutes and evidence, then sends exactly 24 hours in site time", async () => {
    vi.mocked(api.post).mockResolvedValue({ ...rule, submitted_by_me: true });
    await open();
    expect(api.get).toHaveBeenCalledWith(path, { params: { office_id: "east" } });
    expect(screen.getByText(/WIT \(Asia\/Jayapura\)/)).toBeVisible();
    const submit = screen.getByRole("button", { name: "Ajukan perpanjangan" });
    enter("Mulai", "2099-01-01T23:00");
    enter("Selesai", "2099-01-02T23:01");
    fireEvent.click(submit);
    expect(screen.getByRole("alert")).toHaveTextContent("maksimal 24 jam");
    enter("Selesai", "2099-01-02T23:00");
    for (const extra of ["0", "121", "1.5"]) {
      enter(/Tambahan waktu/, extra);
      fireEvent.click(submit);
      expect(screen.getByRole("alert")).toHaveTextContent("1–120 menit");
    }
    enter(/Tambahan waktu/, "120");
    enter("Alasan gangguan", rule.reason);
    enter("Referensi bukti", "    singkat   ");
    fireEvent.click(submit);
    expect(screen.getByRole("alert")).toHaveTextContent("10–500 karakter");
    expect(api.post).not.toHaveBeenCalled();
    enter("Referensi bukti", rule.evidence);
    fireEvent.click(submit);
    await waitFor(() => expect(api.post).toHaveBeenCalledWith(path, {
      office_id: "east", starts_at: "2099-01-01T14:00:00.000Z", ends_at: "2099-01-02T14:00:00.000Z",
      extra_minutes: 120, reason: rule.reason, evidence: rule.evidence,
    }));
    expect(await screen.findByText("Status pengajuan · Menunggu persetujuan")).toBeVisible();
  });

  it.each([["Setujui", "approve", "approved"], ["Tolak", "reject", "rejected"]])(
    "%s requires a separate reviewer and confirmation", async (label, decision, status) => {
      rules = [{ ...rule, id: "mine", submitted_by_me: true }, rule];
      vi.mocked(api.post).mockResolvedValue({ ...rule, status });
      await open();
      const [mine, other] = screen.getAllByRole("article");
      expect(within(mine).queryByRole("button")).toBeNull();
      expect(within(mine).getByText("Menunggu keputusan administrator lain.")).toBeVisible();
      fireEvent.click(within(other).getByRole("button", { name: label }));
      expect(api.post).not.toHaveBeenCalled();
      fireEvent.click(within(other).getByRole("button", { name: "Konfirmasi keputusan" }));
      await waitFor(() => expect(api.post).toHaveBeenCalledWith(path + "/request-1/decision", { decision }));
      expect(await screen.findByText(/Status pengajuan ·/)).toBeVisible();
    },
  );

  it("loads the winning decision after conflict and hides actions for inactive or invalid sites", async () => {
    rules = [rule];
    vi.mocked(api.post).mockImplementation(async () => {
      rules = [{ ...rule, status: "rejected" }];
      throw Object.assign(new Error("conflict"), { status: 409 });
    });
    await open();
    fireEvent.click(screen.getByRole("button", { name: "Setujui" }));
    fireEvent.click(screen.getByRole("button", { name: "Konfirmasi keputusan" }));
    expect(await screen.findByText("Ditolak · 120 menit")).toBeVisible();
    expect(await screen.findByRole("alert")).toHaveTextContent("Periksa daftar terbaru");
    expect(screen.queryByRole("button", { name: "Setujui" })).toBeNull();
    enter("Lokasi terdampak", "west");
    await screen.findByText(/Lokasi tidak aktif/);
    expect(screen.queryByRole("button", { name: "Ajukan perpanjangan" })).toBeNull();
    enter("Lokasi terdampak", "unknown");
    expect(screen.getByRole("alert")).toHaveTextContent("Zona waktu lokasi belum valid");
    expect(api.post).toHaveBeenCalledTimes(1);
  });
});
