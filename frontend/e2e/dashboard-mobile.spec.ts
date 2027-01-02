import { expect, test } from "@playwright/test";
import { dashboardFixture, officeSessionFixture, sosFixture, summarySectionResponse } from "./fixtures/dashboard";

for (const width of [360, 430, 1440]) {
  test(`ringkasan fits the viewport and supports keyboard at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    await page.context().addCookies([
      { name: "sa_access", value: "e2e-token", domain: "127.0.0.1", path: "/" },
    ]);
    await page.route("**/api/auth/session", (route) => route.fulfill({ json: officeSessionFixture }));
    await page.route("**/api/backend/**", (route) => {
      const url = new URL(route.request().url());
      if (url.pathname.endsWith("/admin/dashboard/services")) return route.fulfill({ json: [] });
      if (url.pathname.endsWith("/admin/dashboard/sos")) return route.fulfill({ json: sosFixture });
      return route.fulfill({ json: url.pathname.endsWith("/admin/dashboard/summary")
        ? summarySectionResponse(dashboardFixture, url.searchParams.get("sections"))
        : { items: [] } });
    });
    await page.goto("/dashboard");
    await expect(page.getByRole("heading", { level: 1, name: "Ringkasan" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Peringatan" })).toBeVisible();

    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
    await page.getByRole("list", { name: "Peringatan Ringkasan" })
      .getByText("1 shift berjalan belum check-in melewati toleransi")
      .locator("xpath=ancestor::li")
      .getByRole("button", { name: "Lihat rincian" })
      .focus();
    const overdueRequest = page.waitForRequest((request) => {
      const url = new URL(request.url());
      return url.pathname.endsWith("/admin/dashboard/summary") &&
        url.searchParams.get("sections") === "live" &&
        url.searchParams.get("roster_status") === "not_checked_in_overdue";
    });
    await page.keyboard.press("Enter");
    await overdueRequest;
    await expect(page.getByText("Petugas Belum Absen")).toBeVisible();
    const day = page.getByRole("button", { name: "7 Des · Tidak ada shift terjadwal" });
    await day.focus();
    await expect(day).toHaveAttribute("aria-pressed", "true");

    await expect(page.getByRole("link", {name:"Lihat absensi terlambat"})).not.toBeVisible();
    await page.getByText("Lihat indikator pendukung").click();
    await expect(page.getByRole("link", {name:"Lihat absensi terlambat"})).toBeVisible();
    await expect(page.getByRole("link", {name:"Lihat absensi belum check-in"})).toBeVisible();
    const link = width < 640 ? "Lihat absensi hadir tercatat" : "Lihat absensi terlambat";
    await page.getByRole("link", { name: link }).click();
    await expect(page).toHaveURL((url) => url.pathname === "/attendance/live" &&
      url.searchParams.get("date") === "2026-12-13" &&
      url.searchParams.get("status") === (width < 640 ? "confirmed" : "late"));
  });
}
