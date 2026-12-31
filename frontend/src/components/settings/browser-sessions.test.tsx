import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import { BrowserSessions, MonitorScreen } from "./browser-sessions";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), post: vi.fn(), delete: vi.fn() } }));

it("ends a remote session without logging out this browser", async () => {
  const logout = vi.fn();
  const user = userEvent.setup();
  const browser = { id: "other", label: "Office", current: false, last_login: "2026-10-01T00:00:00Z",
    sessions: [{ current: false, id: "remote", expires_at: "2026-10-02T00:00:00Z" }] };
  vi.mocked(api.get).mockResolvedValueOnce([browser]).mockResolvedValue([]);
  render(<QueryClientProvider client={new QueryClient()}>
    <BrowserSessions actor="admin" close={vi.fn()} logout={logout} />
  </QueryClientProvider>);
  await user.click(await screen.findByRole("button", { name: "Akhiri sesi" }));
  await waitFor(() => expect(api.delete).toHaveBeenCalledWith("auth/web/sessions/remote"));
  await waitFor(() => expect(screen.queryByText("Office")).not.toBeInTheDocument());
  expect(logout).not.toHaveBeenCalled();
});


it("only logs out all devices after confirmation", async () => {
  const logout = vi.fn();
  const user = userEvent.setup();
  const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
  vi.mocked(api.get).mockResolvedValue([]);
  render(<QueryClientProvider client={new QueryClient()}>
    <BrowserSessions actor="admin" close={vi.fn()} logout={logout} />
  </QueryClientProvider>);
  expect(await screen.findByText("Keluar dari semua perangkat")).toBeInTheDocument();
  expect(screen.queryByText("Buka mode monitor")).toBeNull();
  await user.click(screen.getByText("Keluar dari semua perangkat"));
  expect(api.post).not.toHaveBeenCalled();
  await user.click(screen.getByText("Keluar dari semua perangkat"));
  await waitFor(() => expect(logout).toHaveBeenCalledOnce());
  expect(api.post).toHaveBeenCalledWith("auth/web/logout-all", {});
  confirm.mockRestore();
});

it("keeps the aggregate monitor locked on verification failure", async () => {
  const user = userEvent.setup();
  vi.mocked(api.get).mockResolvedValueOnce({generated_at: "2026-12-01T00:00:00Z", hadir_tercatat: 41,
    belum_check_in: 2, kekurangan_personel: 4});
  vi.mocked(api.post).mockRejectedValueOnce(new Error("cancelled"));
  render(<QueryClientProvider client={new QueryClient()}>
    <MonitorScreen actor="admin" logout={vi.fn()} />
  </QueryClientProvider>);
  expect(await screen.findByText("41")).toBeInTheDocument();
  await user.click(screen.getByRole("button", {name: /Verifikasi/}));
  expect(await screen.findByRole("alert")).toHaveTextContent("Mode monitor tetap aktif");
  expect(screen.queryByRole("link")).toBeNull();
});

it("separates personal events from the organization and filters related actions", async () => {
  const user = userEvent.setup();
  const own = {organization_id: "org", can_review: true, roles: ["hr_admin"], method: "webauthn",
    active_devices: 1, pending_notices: 2, recovery_available: true, events: []};
  const first = {id: "a", related: "a", at: "2026-12-01T00:00:00Z", warning: true, label: "Verifikasi ditolak"};
  vi.mocked(api.get).mockResolvedValueOnce([]).mockResolvedValueOnce(own).mockResolvedValueOnce({
    ...own, events: [first, {...first, id: "b", label: "Pemulihan akun"}, {...first, id: "c", related: "c", label: "Lain"}],
  });
  render(<QueryClientProvider client={new QueryClient()}>
    <BrowserSessions actor="admin" close={vi.fn()} logout={vi.fn()} />
  </QueryClientProvider>);
  await user.click(screen.getByText("Akses dan peringatan"));
  expect(await screen.findByText(/2 pemberitahuan tertunda/)).toBeInTheDocument();
  expect(screen.getByText(/Gunakan kode pemulihan/)).toBeInTheDocument();
  await user.click(screen.getByText("Tinjau organisasi"));
  expect(await screen.findByText("Lain")).toBeInTheDocument();
  await user.click(screen.getAllByText("Tindakan terkait")[0]);
  expect(screen.queryByText("Lain")).toBeNull();
  expect(screen.getByText("Pemulihan akun")).toBeInTheDocument();
  expect(api.get).toHaveBeenCalledWith("auth/web/security-center", {params: {organization: true}});
});

it("keeps organizational controls hidden for personal access", async () => {
  vi.mocked(api.get).mockResolvedValueOnce([]).mockResolvedValueOnce({
    organization_id: "org", can_review: false, roles: ["supervisor"], method: "totp",
    active_devices: 0, pending_notices: 0, recovery_available: false, events: [],
  });
  render(<QueryClientProvider client={new QueryClient()}>
    <BrowserSessions actor="supervisor" close={vi.fn()} logout={vi.fn()} />
  </QueryClientProvider>);
  await userEvent.click(screen.getByText("Akses dan peringatan"));
  expect(await screen.findByText(/Kode pemulihan tidak tersedia/)).toBeInTheDocument();
  expect(screen.queryByText("Tinjau organisasi")).toBeNull();
  expect(screen.queryByRole("link")).toBeNull();
});

it("shows the retry instruction without offering self approval", async () => {
  vi.mocked(api.get).mockResolvedValueOnce([]).mockResolvedValueOnce([{
    id: "r", action: "Ganti peran", state: "approved", mine: true, can_decide: false,
    target: "target", organization_id: "org", expires_at: "2026-12-31T00:00:00Z",
  }]);
  render(<QueryClientProvider client={new QueryClient()}>
    <BrowserSessions actor="admin" close={vi.fn()} logout={vi.fn()} />
  </QueryClientProvider>);
  await userEvent.click(screen.getByText("Persetujuan"));
  expect(await screen.findByText(/Ulangi tindakan/)).toBeInTheDocument();
  expect(screen.queryByText("Setujui")).toBeNull();
});
