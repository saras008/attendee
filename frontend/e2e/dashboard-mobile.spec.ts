import { expect, test } from "@playwright/test";
import { dashboardFixture, officeSessionFixture } from "./fixtures/dashboard";

for (const width of [360, 430, 1440]) {
  test(`ringkasan fits the viewport and supports keyboard at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    await page.context().addCookies([
      { name: "sa_access", value: "e2e-token", domain: "127.0.0.1", path: "/" },
    ]);
    await page.route("**/api/auth/session", (route) => route.fulfill({ json: officeSessionFixture }));
    await page.route("**/api/backend/**", (route) => {
      const path = new URL(route.request().url()).pathname;
      return route.fulfill({ json: path.endsWith("/admin/dashboard/summary") ? dashboardFixture : { items: [] } });
    });
    await page.goto("/dashboard");
    await expect(page.getByRole("heading", { level: 1, name: "Ringkasan" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Tindak lanjut" })).toBeVisible();

    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
    const coverage = page.getByRole("button", { name: /shift sudah mulai, belum absen/ });
    await coverage.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByText("Petugas Belum Absen")).toBeVisible();
    const day = page.getByRole("button", { name: "7 Des · Tidak ada shift terjadwal" });
    await day.focus();
    await expect(day).toHaveAttribute("aria-pressed", "true");

    await page.getByRole("link", { name: "Lihat absensi terlambat" }).click();
    await expect(page).toHaveURL(/\/attendance\/live\?.*date=2026-12-13.*status=late/);
  });
}
