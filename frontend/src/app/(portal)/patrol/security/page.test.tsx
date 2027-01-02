import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { apiRequest } from "@/lib/api/client";
import SecurityPage from "./page";

vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({ session: { permissions: { user_id: "actor" } } }),
}));
vi.mock("@/lib/api/client", () => ({ apiRequest: vi.fn() }));
vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams("office_id=A"),
}));

it("keeps SOS failures visible and never displays old post confirmations after changing sites", async () => {
  const client = new QueryClient();
  let release!: () => void;
  const delay = new Promise<void>((resolve) => {
    release = resolve;
  });
  vi.mocked(apiRequest).mockImplementation(async (path) => {
    if (path === "admin/dashboard/services")
      return [
        { office_id: "A", office_name: "Utara" },
        { office_id: "B", office_name: "Selatan" },
      ] as never;
    if (path.endsWith("emergency")) throw Error("offline");
    if (path.endsWith("A/posts")) await delay;
    return [
      {
        id: "gate",
        name: path.endsWith("A/posts") ? "Gerbang lama" : "Gerbang baru",
        minimum: 1,
        filled: 0,
        shortage: 1,
        method: "leader",
        people: [{ name: "Uji", assignment_id: "d", confirmed: false }],
      },
    ] as never;
  });
  const view = render(
    <QueryClientProvider client={client}>
      <SecurityPage />
    </QueryClientProvider>,
  );
  expect(await screen.findByText(/SOS tidak tersedia/)).toBeVisible();
  fireEvent.change(screen.getByLabelText("Lokasi"), { target: { value: "B" } });
  expect(await screen.findByText(/Gerbang baru/)).toBeVisible();
  release();
  await delay;
  expect(screen.queryByText("Gerbang lama")).toBeNull();
  expect(
    screen.getByText(/1 hadir di lokasi · 0\/1 di pos · 1 kurang/),
  ).toBeVisible();
  fireEvent.click(screen.getByRole("button", { name: "Konfirmasi di pos" }));
  await waitFor(() =>
    expect(apiRequest).toHaveBeenCalledWith(
      "guard/security/B/confirm/d",
      expect.objectContaining({ method: "POST" }),
    ),
  );
  view.unmount();
  client.clear();
});

it("renders the next SOS within five seconds on an active dashboard", async () => {
  const client = new QueryClient();
  let available = false;
  vi.mocked(apiRequest).mockImplementation(async (path) => {
    if (path === "admin/dashboard/services")
      return [{ office_id: "A", office_name: "Utara" }] as never;
    if (path.endsWith("emergency") && available)
      return [
        {
          id: "s",
          name: "Petugas uji",
          status: "open",
          push: "Terhambat",
          at: new Date().toISOString(),
        },
      ] as never;
    return [] as never;
  });
  const view = render(
    <QueryClientProvider client={client}>
      <SecurityPage />
    </QueryClientProvider>,
  );
  try {
    await waitFor(() => expect(client.isFetching()).toBe(0));
    const start = performance.now();
    available = true;
    expect(
      await screen.findByText(/SOS · Petugas uji/, {}, { timeout: 4900 }),
    ).toBeVisible();
    expect(performance.now() - start).toBeLessThan(5000);
    expect(screen.getByText(/Push Terhambat/)).toBeVisible();
  } finally {
    view.unmount();
    client.clear();
  }
}, 8000);
