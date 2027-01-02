import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import { ServicePanel, useServices } from "./service-panel";
import { PerformancePanel } from "./performance-panel";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), post: vi.fn() } }));
function Panel({ office }: { office: string }) {
  const query = useServices([office], office, "org", true);
  return <ServicePanel query={query} service="" onSelect={() => {}} />;
}
it("never turns an absent source into zero or renders a late previous site", async () => {
  const client = new QueryClient();
  let release!: () => void;
  const delay = new Promise<void>((resolve) => {
    release = resolve;
  });
  vi.mocked(api.get).mockImplementation(async (_, opts) => {
    const office = opts?.params?.office_id;
    if (office === "old") await delay;
    if (office === "error") throw new Error("offline");
    return [
      {
        office_id: office,
        office_name: office,
        service_line: "cleaning",
        coverage: null,
        as_of: null,
      },
    ] as never;
  });
  const renderSite = (office: string) => (
    <QueryClientProvider client={client}>
      <Panel office={office} />
    </QueryClientProvider>
  );
  const view = render(renderSite("old"));
  view.rerender(renderSite("new"));
  expect(
    await screen.findByText("Ringkasan shift belum tersedia"),
  ).toBeVisible();
  release();
  await delay;
  expect(screen.queryByText(/old/)).toBeNull();
  expect(screen.queryByText(/pos dan insiden/)).toBeNull();
  view.rerender(renderSite("error"));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Layanan tidak tersedia",
  );
  expect(screen.queryByText(/new/)).toBeNull();
  client.clear();
});

it("displays verified productivity independently and clears it after a correction", async () => {
  const client = new QueryClient();
  let corrected = false;
  vi.mocked(api.get).mockImplementation(async (path) => {
    if (path.endsWith("/score")) throw new Error("failed");
    return {
      staff: { a: "Petugas uji" },
      contracts: { test: "Satu" },
      day: "2027-01-01",
      items: [
        {
          id: "id",
          revision: corrected ? 4 : 3,
          task: "Sortir",
          conditions: "Normal",
          members: ["a"],
          unit: "paket",
          target: 1000,
          reported: corrected ? 960 : 950,
          accepted: corrected ? null : 940,
          rejected: corrected ? null : 10,
          percent: corrected ? null : 94,
          history: [],
          can_verify: false,
        },
      ],
    } as never;
  });
  vi.mocked(api.post).mockImplementation(async () => {
    corrected = true;
    return {} as never;
  });
  render(
    <QueryClientProvider client={client}>
      <PerformancePanel office="one" service="manpower" scope={["a"]} />
    </QueryClientProvider>,
  );
  expect(await screen.findByText("94% tercapai")).toBeVisible();
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Penilaian lokasi tidak tersedia",
  );
  fireEvent.click(screen.getByText("Pelaporan dan riwayat"));
  fireEvent.change(screen.getByLabelText("Total hasil dilaporkan"), {
    target: { value: "960" },
  });
  fireEvent.change(screen.getByLabelText("Catatan"), {
    target: { value: "Koreksi" },
  });
  fireEvent.click(screen.getByRole("button", { name: /Koreksi dan minta/ }));
  await waitFor(() =>
    expect(screen.getByText("Belum terverifikasi")).toBeVisible(),
  );
  expect(screen.queryByText("94% tercapai")).toBeNull();
  client.clear();
});
