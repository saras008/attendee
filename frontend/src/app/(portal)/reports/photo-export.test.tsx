import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { PhotoExport } from "./photo-export";

const post = vi.hoisted(() => vi.fn());
vi.mock("./shared", () => ({ useReportScope: () => ["photo-test"] }));
vi.mock("@/lib/api/client", () => ({
  api: {
    get: async (path: string) =>
      path.endsWith("options")
        ? { manage: false, final: false, contracts: [
          { id: "1", client: "x", name: "Example", line: "security", enabled: true },
        ] } : [],
    post,
  },
}));

it("previews one site and customer and requires confirmation for exclusions", async () => {
  const user = userEvent.setup();
  const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
  post.mockResolvedValue({ photos: 3, people: 1, duties: 2, excluded: ["driver"], missing: 1, token: "approved" });
  const query = new QueryClient();
  render(<QueryClientProvider client={query}><PhotoExport office="site" anchor="2024-02-21" /></QueryClientProvider>);
  await user.click(await screen.findByRole("button", { name: "Rekap berfoto" }));
  expect(screen.queryByText("FINAL dari periode terkunci")).toBeNull();
  const submit = screen.getByRole("button", { name: "Periksa dan buat DRAFT" });
  await user.click(submit);
  expect(confirm).toHaveBeenCalledWith(expect.stringContaining("driver"));
  expect(post).toHaveBeenCalledTimes(1);
  await user.click(submit);
  await waitFor(() => expect(post).toHaveBeenCalledWith("reports/photos?confirm=approved", {
    office: "site", client: "x", service: "all", start: "2024-02-01", end: "2024-02-29", final: false,
  }));
  confirm.mockRestore();
  query.clear();
});
