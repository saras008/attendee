import { expect, test } from "@playwright/test";
import {
  officeSessionFixture,
  dashboardFixture,
  sosFixture,
  summarySectionResponse,
} from "./fixtures/dashboard";

for (const width of [360, 768, 1440]) {
  test(
    "Navigasi, preferensi dan kegagalan lokasi " + width,
    async ({ page }) => {
      await page.setViewportSize({ width, height: 844 });
      await page.context().addCookies([
        {
          name: "sa_access",
          value: "e2e-token",
          domain: "127.0.0.1",
          path: "/",
        },
      ]);
      let options = {
        version: 0,
        home: "/dashboard",
        favorites: ["/settings", "/offices"],
        compact: false,
        hide_region: false,
        contract: "",
        summary_first: true,
        tips: false,
        language: "id",
        office_id: null,
      };
      await page.route("**/api/auth/session", (r) =>
        r.fulfill({ json: officeSessionFixture }),
      );
      await page.route("**/api/backend/**", (r) => {
        const url = new URL(r.request().url());
        if (url.pathname.endsWith("/admin/dashboard/services")) return r.fulfill({ json: [] });
        if (url.pathname.endsWith("/admin/dashboard/sos")) return r.fulfill({ json: sosFixture });
        if (url.pathname.endsWith("/workspace")) {
          if (r.request().method() === "PUT")
            options = { ...r.request().postDataJSON(), version: 1 };
          return r.fulfill({ json: { options, sites: [], can_send: false } });
        }
        if (url.pathname.endsWith("/workspace/grants"))
          return r.fulfill({ json: [] });
        if (url.pathname.endsWith("/site-clients"))
          return r.fulfill({
            status: 503,
            json: { detail: "Gangguan sementara" },
          });
        return r.fulfill({
          json: url.pathname.endsWith("/admin/dashboard/summary")
            ? summarySectionResponse(
                dashboardFixture,
                url.searchParams.get("sections"),
              )
            : { items: [] },
        });
      });
      await page.goto("/dashboard");
      const alarm = page.getByRole("heading", {
        name: "Peringatan",
        exact: true,
      });
      await expect(alarm).toBeVisible();
      const opener = page.getByRole("button", {
        name: "Preferensi dan pelimpahan",
      });
      await opener.focus();
      await page.keyboard.press("Enter");
      const compact = page.getByRole("checkbox", { name: "Tabel ringkas" });
      await compact.focus();
      await page.keyboard.press("Space");
      await page.getByRole("button", { name: "Simpan preferensi" }).click();
      await expect.poll(() => options.version).toBe(1);
      expect(options.favorites).toEqual(["/offices"]);
      expect(options.compact).toBe(true);
      await page.keyboard.press("Escape");
      await expect(opener).toBeFocused();
      await expect(alarm).toBeVisible();
      if (width < 1024) {
        const trigger = page.getByRole("button", { name: "Buka navigasi" });
        await trigger.focus();
        await page.keyboard.press("Enter");
        await expect(page.getByRole("dialog")).toBeVisible();
      }
      const nav = page.getByRole("navigation", { name: "Navigasi utama" });
      await expect(nav.getByText("Favorit")).toBeVisible();
      await expect(nav.locator('a[href="/settings"]')).toHaveCount(0);
      await nav
        .getByRole("link", { name: "Lokasi operasional", exact: true })
        .first()
        .focus();
      await page.keyboard.press("Enter");
      await expect(
        page.getByText("Data lokasi operasional belum bisa dimuat."),
      ).toBeVisible({ timeout: 15000 });
      await expect(page.getByText("Belum ada lokasi operasional")).toHaveCount(
        0,
      );
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth - window.innerWidth,
        ),
      ).toBeLessThanOrEqual(1);
    },
  );
}

test("Tautan lama hanya meneruskan parameter daftar yang aman", async ({
  page,
}) => {
  await page
    .context()
    .addCookies([
      { name: "sa_access", value: "e2e-token", domain: "127.0.0.1", path: "/" },
    ]);
  for (const [old, target] of [
    ["site-client", "offices"],
    ["audit-logs", "audit"],
    ["users", "settings"],
    ["driver/dashboard", "driver/monitor"],
  ]) {
    const response = await page.request.get(
      "/" + old + "?page=2&page_size=50&token=abaikan&next=//external",
      { maxRedirects: 0 },
    );
    expect([307, 308]).toContain(response.status());
    expect(new URL(response.headers().location, response.url()).href).toBe(
      new URL("/" + target + "?page=2&page_size=50", response.url()).href,
    );
  }
});
