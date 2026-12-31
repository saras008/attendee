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

it("requires explicit partial mode and keeps the recovery file available", async () => {
  const post = vi.mocked(api.post);
  post.mockImplementation(async path => ({
    total_rows: 2, valid_rows: 1, invalid_rows: 1, errors: [], preview: [],
    created: path.endsWith("/validate") ? 0 : 1,
    retry_csv: path.endsWith("/validate") ? null : "employee_number\nERR",
  }) as never);
  render(<QueryClientProvider client={new QueryClient()}>
    <EmployeeImportDialog organizations={[{ id:"one",name:"Org" }]} initialOrganization="one" onClose={vi.fn()} onImported={vi.fn()} />
  </QueryClientProvider>);
  fireEvent.change(screen.getByLabelText("File karyawan"), { target: { files: [new File(["csv"],"new.csv")] } });
  fireEvent.click(screen.getByRole("button",{ name:"Validasi CSV" }));
  const toggle = await screen.findByRole("checkbox");
  expect(screen.queryByText("Impor 1 karyawan")).toBeNull();
  fireEvent.click(toggle);
  fireEvent.click(screen.getByText("Impor 1 karyawan"));
  expect(await screen.findByText("Unduh CSV baris gagal (1)")).toBeVisible();
  expect(post.mock.lastCall?.[2]?.form?.get("atomic")).toBe("false");
});

it("previews a changed date from Excel without enabling an overwrite", async () => {
  vi.mocked(api.post).mockResolvedValue({
    total_rows:1, valid_rows:0, invalid_rows:1, errors:[], created:0,
    preview:[{row:2, employee_number:"K1", full_name:"Uji", service_line:"security", outcome:"conflict",
      differences:["hire_date"],changes:{ hire_date:["2031-03-31","2031-04-01"] }}],
  });
  render(<QueryClientProvider client={new QueryClient()}>
    <EmployeeImportDialog organizations={[{ id:"one",name:"Org" }]} initialOrganization="one" onClose={vi.fn()} onImported={vi.fn()} />
  </QueryClientProvider>);
  fireEvent.change(screen.getByLabelText("File karyawan"), {target:{files:[new File(["data"],"data.xlsx")]}});
  fireEvent.click(screen.getByText("Validasi Excel"));
  expect(await screen.findByText(/2031-03-31 → 2031-04-01/)).toBeVisible();
  expect(screen.queryByRole("button", {name:/Impor \d+ karyawan/})).toBeNull();
});
