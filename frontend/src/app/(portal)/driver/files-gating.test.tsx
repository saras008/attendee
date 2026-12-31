import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import { ContractFiles } from "./files";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn() } }));
vi.mock("@/lib/auth/passkeys", () => ({ stepUp: vi.fn() }));

it.each([["complaint", "rating"], ["replacement", "schedule"]])(
  "offers only enabled case types starting with %s",
  async (one, two) => {
    vi.mocked(api.get).mockResolvedValue({
      enabled_kinds: [one, two], role: "main", today: "2027-01-02", contracts: [],
      files: [{ id: "hidden", kind: "timesheet", data: { name: "Hidden detail" } }],
    });
    render(<QueryClientProvider client={new QueryClient()}>
      <ContractFiles drivers={[{ employee_id: "a", contract_id: "b", name: "Test", site: "Site" }]} />
    </QueryClientProvider>);
    const select = await screen.findByLabelText(/Jenis/);
    expect(Array.from(select.querySelectorAll("option"), opt => opt.value)).toEqual([one, two]);
    expect(select).toHaveValue(one);
    expect(screen.queryByText(/Hidden detail/)).toBeNull();
  },
);
