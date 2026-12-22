import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/ui/toast";
import type { PermissionsPayload } from "@/lib/api/types";

const apiGet = vi.fn();
const apiPost = vi.fn();

vi.mock("@/lib/api/client", () => ({
  api: {
    get: (...args: unknown[]) => apiGet(...args),
    post: (...args: unknown[]) => apiPost(...args),
    patch: vi.fn(),
  },
}));

vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({
    session: {
      user: { id: "u1", full_name: "HR" },
      permissions: {
        organization_id: "org-1",
        roles: ["hr_admin"],
        permissions: {
          "departments.read": true,
          "departments.write": true,
          "positions.write": true,
        },
      } as unknown as PermissionsPayload,
    },
    can: (key: string) => ["departments.read", "departments.write", "positions.write"].includes(key),
  }),
}));

import StructurePage from "./page";

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <StructurePage />
      </ToastProvider>
    </QueryClientProvider>,
  );
}

describe("StructurePage", () => {
  beforeEach(() => {
    apiGet.mockReset();
    apiPost.mockReset();
    apiGet.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 100, pages: 1 });
    apiPost.mockResolvedValue({ id: "created", code: "CLN", name: "Cleaning", status: "active" });
  });

  it("creates a department in the current organization", async () => {
    const user = userEvent.setup();
    renderPage();

    await user.click(screen.getByRole("button", { name: /Buat Divisi/i }));
    await user.type(screen.getByLabelText("Kode"), "cln");
    await user.type(screen.getByLabelText("Nama"), "Cleaning");
    await user.click(screen.getByRole("button", { name: "Simpan" }));

    await waitFor(() =>
      expect(apiPost).toHaveBeenCalledWith(
        "departments",
        expect.objectContaining({ code: "CLN", name: "Cleaning" }),
        expect.objectContaining({ params: { organization_id: "org-1" } }),
      ),
    );
  });

  it("creates a position from the Jabatan tab", async () => {
    const user = userEvent.setup();
    renderPage();

    await user.click(screen.getByRole("tab", { name: "Jabatan" }));
    await user.click(screen.getByRole("button", { name: /Buat Jabatan/i }));
    await user.type(screen.getByLabelText("Kode"), "SPV");
    await user.type(screen.getByLabelText("Nama"), "Supervisor");
    await user.click(screen.getByRole("button", { name: "Simpan" }));

    await waitFor(() =>
      expect(apiPost).toHaveBeenCalledWith(
        "positions",
        expect.objectContaining({ code: "SPV", name: "Supervisor" }),
        expect.objectContaining({ params: { organization_id: "org-1" } }),
      ),
    );
  });
});
