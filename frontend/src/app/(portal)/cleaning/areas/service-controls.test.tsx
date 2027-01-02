import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import { RunSettings, RubricSettings } from "./run-settings";
import { Inventory } from "./inventory";

vi.mock("@/lib/api/client", () => ({
  api: { post: vi.fn(), get: vi.fn(), put: vi.fn() },
}));

function show(children: React.ReactNode) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      {children}
    </QueryClientProvider>,
  );
}

it("previews the overnight interval count and submits a stable series id", async () => {
  show(
    <RunSettings
      task={{
        id: "run",
        planned_start: "2027-01-01T22:00:00+07:00",
        planned_end: "2027-01-02T06:00:00+07:00",
      }}
    />,
  );
  fireEvent.click(screen.getByText("Bagi jadwal berulang"));
  expect(screen.getByText(/8 pelaksanaan sampai/)).toBeVisible();
  fireEvent.click(screen.getByText("Bagi jadwal"));
  await waitFor(() =>
    expect(api.post).toHaveBeenCalledWith(
      "cleaning/area-assignments/run/runs",
      { minutes: 60, series: expect.any(String) },
    ),
  );
});
it("rejects incomplete weights and sends critical codes", async () => {
  show(
    <RubricSettings
      task={{ id: "run", checklist_items: [{ code: "A", label: "Kaca" }] }}
    />,
  );
  fireEvent.click(screen.getByText("Bobot inspeksi"));
  const weight = screen.getByLabelText("Bobot Kaca");
  fireEvent.change(weight, { target: { value: "99" } });
  expect(screen.getByText("Simpan bobot")).toBeDisabled();
  fireEvent.change(weight, { target: { value: "100" } });
  fireEvent.click(screen.getByLabelText("Kritis"));
  fireEvent.click(screen.getByText("Simpan bobot"));
  await waitFor(() =>
    expect(api.put).toHaveBeenCalledWith(
      "cleaning/area-assignments/run/rubric",
      { minimum: 80, version: 0, critical: ["A"], weights: { A: 100 } },
    ),
  );
});
it("warns at the supply threshold for the selected office", async () => {
  vi.mocked(api.get).mockResolvedValue({
    items: [
      {
        id: "item",
        name: "Sabun",
        unit: "liter",
        stock: 2,
        minimum: 2,
        low: true,
        equipment: false,
      },
    ],
    events: [],
  });
  show(<Inventory office="office" />);
  fireEvent.click(screen.getByText("Bahan dan peralatan"));
  expect(await screen.findByRole("alert")).toHaveTextContent("Stok menipis");
  expect(api.get).toHaveBeenCalledWith(
    "cleaning/supplies/office",
    expect.anything(),
  );
});
