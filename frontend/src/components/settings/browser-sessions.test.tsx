import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import { BrowserSessions } from "./browser-sessions";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), delete: vi.fn() } }));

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
