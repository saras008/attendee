import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { EmployeeImportDialog } from "./employee-import-dialog";
import { api } from "@/lib/api/client";

vi.mock("@/lib/api/client", () => ({ api: { post: vi.fn() }, apiDownload: vi.fn() }));

it("requires validation for the selected organization before atomic import", async () => {
  const onImported = vi.fn();
  const post = vi.mocked(api.post);
  post.mockImplementation(async (path) => ({
    total_rows: 1,
    valid_rows: 1,
    invalid_rows: 0,
    created: path.endsWith("/validate") ? 0 : 1,
    errors: [],
    preview: [{ row: 2, employee_number: "WORK-1", full_name: "Cleaning Worker", service_line: "cleaning" }],
  }) as never);

  render(<QueryClientProvider client={new QueryClient()}>
    <EmployeeImportDialog organizations={[{ id: "one", name: "Organisasi Satu" }, { id: "two", name: "Organisasi Dua" }]}
      initialOrganization="one" onClose={vi.fn()} onImported={onImported} />
  </QueryClientProvider>);

  const file = new File(["csv"], "employees.csv", { type: "text/csv" });
  fireEvent.change(screen.getByLabelText("File karyawan"), { target: { files: [file] } });
  fireEvent.click(screen.getByRole("button", { name: "Validasi CSV" }));
  expect(await screen.findByText("Cleaning Worker")).toBeInTheDocument();
  expect(post.mock.lastCall?.[0]).toBe("employees/import/validate");

  fireEvent.change(screen.getByLabelText("Organisasi tujuan"), { target: { value: "two" } });
  expect(screen.queryByRole("button", { name: "Impor 1 karyawan" })).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Validasi CSV" }));
  fireEvent.click(await screen.findByRole("button", { name: "Impor 1 karyawan" }));

  expect(await screen.findByText("1 profil berhasil diimpor.")).toBeInTheDocument();
  expect(post.mock.lastCall?.[2]?.params).toEqual({ organization_id: "two" });
  expect(post.mock.lastCall?.[2]?.form?.get("atomic")).toBe("true");
  expect(onImported).toHaveBeenCalledWith(1);
});
