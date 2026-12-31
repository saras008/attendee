import { render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { AuthenticatorSetup } from "./authenticator-setup";

const toDataURL = vi.hoisted(() => vi.fn<() => Promise<string>>());
vi.mock("qrcode", () => ({ default: { toDataURL } }));

const account = { email: "test+hr@example.com", secret: "A".repeat(32) };

it("encodes the account and backend TOTP parameters locally", async () => {
  toDataURL.mockResolvedValueOnce("data:image/png;base64,AA==");
  render(<AuthenticatorSetup {...account} />);
  await screen.findByRole("img", { name: /Google Authenticator/ });
  expect(toDataURL).toHaveBeenCalledWith(
    "otpauth://totp/Smart%20Attendance:test%2Bhr%40example.com" +
    `?secret=${account.secret}&issuer=Smart%20Attendance&algorithm=SHA1&digits=6&period=30`,
    expect.any(Object),
  );
});

it("reveals manual setup if QR generation fails", async () => {
  toDataURL.mockRejectedValueOnce(new Error());
  render(<AuthenticatorSetup {...account} />);
  await screen.findByRole("alert");
  expect(screen.getByText(account.secret)).toBeVisible();
});
