import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { ToastProvider } from "@/components/ui/toast";
import AnnouncementsPage from "./page";

const { get, post } = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("@/lib/api/client", () => ({ api: { get, post } }));

it("shows announcement statistics and resets the notification scope when the audience changes", async () => {
  get.mockImplementation(async (path: string, options) => path.includes("offices")
    ? { total: 101, pages: 2, items: options.params.page === 2
      ? [{ id: "site", name: "Gedung A" }]
      : Array.from({ length: 100 }, (_, i) => ({ id: String(i), name: "Lokasi " + i })) }
    : [{
      id: "announcement", title: "Briefing sore", body: "Berkumpul di lobi.", office_id: "site",
      created_at: "2026-12-15T05:00:00Z", expires_at: null,
      recipient_count: 12, read_count: 5, acknowledged_count: 3, requires_acknowledgement: false,
    }]);
  post.mockResolvedValue({});
  const user = userEvent.setup();
  render(<QueryClientProvider client={new QueryClient()}><ToastProvider><AnnouncementsPage /></ToastProvider></QueryClientProvider>);
  const item = await screen.findByRole("article");
  expect(item).toHaveTextContent("Penerima12");
  expect(item).toHaveTextContent("Konfirmasi tidak diwajibkan");

  await user.type(screen.getByLabelText("Judul"), "Briefing pagi");
  await user.type(screen.getByLabelText("Isi pengumuman"), "Berkumpul di pos.");
  const notify = screen.getByLabelText("Notifikasi lonceng");
  await user.selectOptions(notify, "organization");
  await user.selectOptions(screen.getByLabelText("Tujuan"), "site");
  expect(notify).toHaveValue("");
  await user.click(screen.getByRole("button", { name: "Kirim pengumuman" }));
  await waitFor(() => expect(post).toHaveBeenCalledWith(expect.any(String), {
    title: "Briefing pagi", body: "Berkumpul di pos.", office_id: "site",
    requires_acknowledgement: false, expires_at: null,
  }));
});
