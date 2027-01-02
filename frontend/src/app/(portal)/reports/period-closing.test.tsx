import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { PeriodClosing } from "./period-closing";

const { get, post } = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));
vi.mock("@/lib/api/client", () => ({ api: { get, post } }));
vi.mock("./shared", () => ({ useReportScope: () => ["user"] }));

it("mengirim kontrak dan tenggat secara terpisah serta meminta konfirmasi ulang", async () => {
  const period = {
    id: "r",
    kind: "billing",
    contract_id: "c",
    revision: 1,
    start: "2025-01-01",
    end: "2025-01-31",
    deadline: "2025-02-10",
    version: 5,
    state: "locked",
    actions: ["revise"],
    blockers: [],
    history: [],
  };
  get.mockResolvedValue({
    items: [period],
    contracts: [{ id: "c", label: "Cabang" }],
  });
  post.mockResolvedValue(period);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <PeriodClosing office="o" start={period.start} end={period.end} />
    </QueryClientProvider>,
  );
  fireEvent.change(await screen.findByLabelText("Lingkup periode"), {
    target: { value: "c" },
  });
  fireEvent.change(screen.getByLabelText("Tenggat"), {
    target: { value: period.deadline },
  });
  fireEvent.click(screen.getByText("Buat periode"));
  await waitFor(() =>
    expect(post).toHaveBeenCalledWith("reports/periods", {
      office_id: "o",
      contract_id: "c",
      start: period.start,
      end: period.end,
      deadline: period.deadline,
      kind: "billing",
    }),
  );
  await waitFor(() => expect(screen.getByText("Buat periode")).toBeEnabled());
  expect(screen.queryByText("Kunci periode")).toBeNull();
  fireEvent.change(screen.getByLabelText("Alasan"), {
    target: { value: "Koreksi" },
  });
  fireEvent.change(screen.getByLabelText("Dampak"), {
    target: { value: "Durasi" },
  });
  fireEvent.click(screen.getByText("Ajukan revisi"));
  expect(post).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByText("Konfirmasi · Ajukan revisi"));
  await waitFor(() =>
    expect(post).toHaveBeenCalledWith("reports/periods/r", {
      action: "revise",
      version: 5,
      reason: "Koreksi",
      impact: "Durasi",
    }),
  );
});
