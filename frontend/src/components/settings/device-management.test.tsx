import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import { DeviceManagement } from "./device-management";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), post: vi.fn() } }));
vi.mock("@/lib/auth/passkeys", () => ({ stepUp: vi.fn() }));
const row = { id: "example", name: "Petugas Uji", organization: "Unit A", office: "Pos Selatan",
  state: "active", date: "2026-12-20T12:00:00Z" };

beforeEach(() => vi.resetAllMocks());

async function open(items: object[], supervisor = false, fresh = false) {
  vi.mocked(api.get).mockResolvedValue({ items, fresh_mfa: fresh });
  const user = userEvent.setup();
  render(<QueryClientProvider client={new QueryClient()}>
    <DeviceManagement actor="actor" supervisor={supervisor} />
  </QueryClientProvider>);
  await user.click(screen.getByRole("button", { name: "Manajemen Perangkat" }));
  await screen.findByText("Petugas Uji");
  return user;
}

it("limits the supervisor to a referral, including when MFA is fresh", async () => {
  const user = await open([row], true, true);
  expect(screen.queryByText("Cabut akses")).toBeNull();
  expect(screen.queryByText("Tangguhkan")).toBeNull();
  expect(screen.queryByText("Riwayat Keputusan")).toBeNull();
  await user.click(screen.getByRole("button", { name: "Laporkan ke HR" }));
  const dialog = within(await screen.findByRole("dialog"));
  const submit = dialog.getByRole("button", { name: "Laporkan ke HR" });
  expect(submit).toBeDisabled();
  await user.type(dialog.getByLabelText("Alasan tindakan"), " HP hilang ");
  await user.click(submit);
  await waitFor(() => expect(api.post).toHaveBeenCalledWith("/admin/device-referrals/example", { reason: "HP hilang" }));
});

it("prevents a second report from the supervisor", async () => {
  await open([{ ...row, referred: true }], true);
  expect(screen.getByText("Sudah dilaporkan ke HR")).toBeInTheDocument();
  expect(screen.queryByText("Laporkan ke HR")).toBeNull();
});

it("separates last contact, offline sync and account risk", async () => {
  const user = await open([{ ...row, last_seen_at: row.date, last_sync_at: null, account_apk_risk: "high",
    model: "Test Mobile", os_version: "Android 16", app_version: "1.2.3" }]);
  await user.click(screen.getByText("Perangkat Aktif"));
  expect(await screen.findByText(/Kontak terakhir/)).toBeInTheDocument();
  expect(screen.getByText(/Sinkronisasi absensi luring terakhir · Belum tercatat/)).toBeInTheDocument();
  expect(screen.getByText(/Risiko APK akun .*Tinggi/)).toBeInTheDocument();
  expect(screen.getByText("Pos Selatan")).toBeInTheDocument();
  expect(screen.queryByText("Cabut akses")).toBeNull();
});

it.each([[false,true,true,false],[true,false,true,false],[true,true,false,false],[true,true,true,true]])(
  "requires fresh MFA %s, independent reviewer %s, verified evidence %s", async (fresh, independent, verified, allow) => {
    await open([{ ...row, state: "pending", kind: "recovery", independent, identity_verified: verified }], false, fresh);
    expect(Boolean(screen.queryByText("Setujui"))).toBe(allow);
  },
);

it("displays expired activation and a decision reason without offering approval again", async () => {
  const user = await open([{ ...row, state: "approved", kind: "recovery", independent: true,
    identity_verified: true, expires_at: "2020-01-01T00:00:00Z", reason: "Catatan pemeriksaan" }], false, true);
  await user.click(screen.getByText("Riwayat Keputusan"));
  expect(await screen.findByText(/Masa aktivasi berakhir/)).toBeInTheDocument();
  expect(screen.getByText(/Catatan pemeriksaan/)).toBeInTheDocument();
  expect(screen.queryByText("Setujui")).toBeNull();
});
