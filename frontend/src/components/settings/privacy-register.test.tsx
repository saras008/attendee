import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { api } from "@/lib/api/client";
import { stepUp } from "@/lib/auth/passkeys";
import { PrivacyRegister } from "./privacy-register";

vi.mock("@/lib/api/client", () => ({ api: { get: vi.fn(), post: vi.fn() } }));
vi.mock("@/lib/auth/passkeys", () => ({ stepUp: vi.fn() }));
vi.mock("@/hooks/use-session", () => ({ useSession: () => ({ session: { permissions: { user_id: "admin", organization_id: "org" } } }) }));

it("requires verification and hides self approval", async () => {
  const user = userEvent.setup();
  vi.mocked(api.get).mockResolvedValue([{ id: "one", reference: "REF-01", kind: "hold", state: "pending", independent: false }]);
  render(<QueryClientProvider client={new QueryClient()}><PrivacyRegister /></QueryClientProvider>);
  expect(await screen.findByText(/REF-01/)).toBeVisible();
  expect(screen.queryByText("Sahkan")).toBeNull();
  await user.selectOptions(screen.getByLabelText("Jenis"), "face_consent");
  expect(screen.getByLabelText(/Berlaku sampai/)).toBeRequired();
  await user.selectOptions(screen.getByLabelText("Jenis"), "deletion");
  await user.type(screen.getByLabelText("Nomor karyawan"), "EMP-01");
  await user.type(screen.getByLabelText("Kode berkas"), "REF-02");
  vi.mocked(stepUp).mockRejectedValueOnce(new Error("cancelled"));
  await user.click(screen.getByText("Catat perkara"));
  expect(await screen.findByRole("alert")).toBeVisible();
  expect(api.post).not.toHaveBeenCalled();
  await user.click(screen.getByText("Catat perkara"));
  await waitFor(() => expect(api.post).toHaveBeenCalledWith("/privacy/cases", {
    kind: "deletion", employee_number: "EMP-01", reference: "REF-02", review_at: null,
  }));
});
