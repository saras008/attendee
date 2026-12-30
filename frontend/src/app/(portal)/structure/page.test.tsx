import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ToastProvider } from "@/components/ui/toast";
import type { PermissionsPayload } from "@/lib/api/types";

const apiGet = vi.fn();
const apiPost = vi.fn();
const apiPatch = vi.fn();
const routerReplace = vi.fn();
const navigation = vi.hoisted(() => {
  let query = "";
  const listeners = new Set<() => void>();
  return {
    getQuery: () => query,
    setQuery: (next: string) => {
      query = next;
      listeners.forEach((listener) => listener());
    },
    subscribe: (listener: () => void) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
});
const sessionState = vi.hoisted(() => ({
  is_super_admin: false,
  permissions: ["departments.read", "departments.write", "positions.read", "positions.write"] as string[],
}));

vi.mock("@/lib/api/client", () => ({
  api: {
    get: (...args: unknown[]) => apiGet(...args),
    post: (...args: unknown[]) => apiPost(...args),
    patch: (...args: unknown[]) => apiPatch(...args),
  },
}));

vi.mock("next/navigation", async () => {
  const { useSyncExternalStore } = await import("react");
  return {
    useSearchParams: () => new URLSearchParams(
      useSyncExternalStore(navigation.subscribe, navigation.getQuery, navigation.getQuery),
    ),
    useRouter: () => ({ replace: (...args: unknown[]) => routerReplace(...args) }),
  };
});

vi.mock("@/hooks/use-session", () => ({
  useSession: () => ({
    session: {
      user: { id: "u1", full_name: "HR" },
      permissions: {
        organization_id: sessionState.is_super_admin ? "" : "org-1",
        roles: [sessionState.is_super_admin ? "super_admin" : "hr_admin"],
        is_super_admin: sessionState.is_super_admin,
        permissions: Object.fromEntries(sessionState.permissions.map((key) => [key, true])),
      } as unknown as PermissionsPayload,
    },
    can: (key: string) => sessionState.permissions.includes(key),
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
    navigation.setQuery("");
    sessionState.is_super_admin = false;
    sessionState.permissions = ["departments.read", "departments.write", "positions.read", "positions.write"];
    routerReplace.mockReset();
    apiGet.mockReset();
    apiPost.mockReset();
    apiPatch.mockReset();
    apiGet.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20, pages: 1 });
    apiPost.mockResolvedValue({ id: "created", code: "CLN", name: "Cleaning", status: "active" });
    apiPatch.mockResolvedValue({ id: "d1", code: "CLN", name: "Cleaning", status: "inactive" });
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
    navigation.setQuery("tab=positions");
    const user = userEvent.setup();
    renderPage();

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

  it("switches tabs via the canonical deep link", async () => {
    const user = userEvent.setup();
    renderPage();

    await user.click(screen.getByRole("tab", { name: "Jabatan" }));

    expect(routerReplace).toHaveBeenCalledWith("/structure?tab=positions", { scroll: false });
  });

  it("resets filters when switching tabs", async () => {
    routerReplace.mockImplementation((url: string) => {
      navigation.setQuery(url.split("?")[1] ?? "");
    });
    const user = userEvent.setup();
    renderPage();

    await user.type(screen.getByLabelText("Cari divisi"), "cln");
    await user.click(screen.getByRole("tab", { name: "Jabatan" }));

    expect((screen.getByLabelText("Cari jabatan") as HTMLInputElement).value).toBe("");
  });

  it("edits an existing item with PATCH detail", async () => {
    apiGet.mockResolvedValue({
      items: [{ id: "d1", organization_id: "org-1", code: "CLN", name: "Cleaning", description: "Lama", status: "active" }],
      total: 1, page: 1, page_size: 20, pages: 1,
    });
    const user = userEvent.setup();
    renderPage();

    await user.click(await screen.findByRole("button", { name: /Edit/i }));
    await user.clear(screen.getByLabelText("Nama"));
    await user.type(screen.getByLabelText("Nama"), "Cleaning Baru");
    await user.clear(screen.getByLabelText("Deskripsi (opsional)"));
    await user.click(screen.getByRole("button", { name: "Simpan" }));

    await waitFor(() =>
      expect(apiPatch).toHaveBeenCalledWith(
        "departments/d1",
        expect.objectContaining({ code: "CLN", name: "Cleaning Baru", description: null }),
      ),
    );
  });

  it("shows the backend conflict message when deactivation fails", async () => {
    apiGet.mockResolvedValue({
      items: [{ id: "d1", organization_id: "org-1", code: "CLN", name: "Cleaning", status: "active" }],
      total: 1, page: 1, page_size: 20, pages: 1,
    });
    apiPatch.mockRejectedValueOnce(new Error("Divisi masih digunakan oleh karyawan sehingga tidak dapat dinonaktifkan"));
    const user = userEvent.setup();
    renderPage();

    await user.click(await screen.findByRole("button", { name: /Nonaktifkan/i }));

    await waitFor(() =>
      expect(screen.getByText("Divisi masih digunakan oleh karyawan sehingga tidak dapat dinonaktifkan")).toBeTruthy(),
    );
    expect(apiPatch).toHaveBeenCalledWith("departments/d1/status", { status: "inactive" });
  });

  it("sends search, status and page filters to the backend", async () => {
    const user = userEvent.setup();
    renderPage();

    await user.type(screen.getByLabelText("Cari divisi"), "cln");
    await user.selectOptions(screen.getByLabelText("Filter status"), "active");

    await waitFor(() =>
      expect(apiGet).toHaveBeenCalledWith("departments", {
        params: { page: 1, page_size: 20, organization_id: "org-1", search: "cln", status: "active" },
      }),
    );
  });

  it("paginates with server-side controls", async () => {
    apiGet.mockResolvedValue({
      items: [{ id: "d1", organization_id: "org-1", code: "CLN", name: "Cleaning", status: "active" }],
      total: 30, page: 1, page_size: 20, pages: 2,
    });
    const user = userEvent.setup();
    renderPage();

    await user.click(await screen.findByRole("button", { name: /Berikutnya/i }));

    await waitFor(() =>
      expect(apiGet).toHaveBeenCalledWith("departments", {
        params: { page: 2, page_size: 20, organization_id: "org-1", search: undefined, status: undefined },
      }),
    );
  });

  it("keeps the selected organization when switching tabs as super admin", async () => {
    sessionState.is_super_admin = true;
    routerReplace.mockImplementation((url: string) => {
      navigation.setQuery(url.split("?")[1] ?? "");
    });
    apiGet.mockImplementation((endpoint: string) => {
      if (endpoint === "organizations") {
        return Promise.resolve({
          items: [{ id: "org-9", name: "Organisasi Baru" }],
          total: 1, page: 1, page_size: 100, pages: 1,
        });
      }
      return Promise.resolve({ items: [], total: 0, page: 1, page_size: 20, pages: 1 });
    });
    const user = userEvent.setup();
    renderPage();

    await screen.findByRole("option", { name: "Organisasi Baru" });
    await user.selectOptions(screen.getByLabelText("Pilih organisasi struktur"), "org-9");
    await user.click(screen.getByRole("tab", { name: "Jabatan" }));

    expect((screen.getByLabelText("Pilih organisasi struktur") as HTMLSelectElement).value).toBe("org-9");
    await waitFor(() =>
      expect(apiGet).toHaveBeenCalledWith("positions", {
        params: { page: 1, page_size: 20, organization_id: "org-9", search: undefined, status: undefined },
      }),
    );
  });

  it("labels inactive items as Nonaktif", async () => {
    apiGet.mockResolvedValue({
      items: [{ id: "d2", organization_id: "org-1", code: "OLD", name: "Lama", status: "inactive" }],
      total: 1, page: 1, page_size: 20, pages: 1,
    });
    renderPage();

    expect(await screen.findByText("Nonaktif")).toBeTruthy();
  });

  it("retries fetching the list after an error", async () => {
    apiGet.mockRejectedValueOnce(new Error("offline")).mockResolvedValueOnce({
      items: [], total: 0, page: 1, page_size: 20, pages: 1,
    });
    const user = userEvent.setup();
    renderPage();

    await user.click(await screen.findByRole("button", { name: /Coba lagi/i }));

    await waitFor(() => expect(apiGet).toHaveBeenCalledTimes(2));
    expect(await screen.findByText(/Belum ada divisi/i)).toBeTruthy();
  });

  it("rejects an invalid code before submitting", async () => {
    const user = userEvent.setup();
    renderPage();

    await user.click(screen.getByRole("button", { name: /Buat Divisi/i }));
    await user.type(screen.getByLabelText("Kode"), "cln!");
    await user.type(screen.getByLabelText("Nama"), "Cleaning");
    await user.click(screen.getByRole("button", { name: "Simpan" }));

    expect(screen.getByRole("alert").textContent).toContain("Kode hanya boleh berisi huruf A-Z");
    expect(apiPost).not.toHaveBeenCalled();
  });
});
