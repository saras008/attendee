import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.route("**/api/auth/session", (route) =>
    route.fulfill({ status: 401, contentType: "application/json", body: JSON.stringify({ error: "No active session" }) }),
  );
});

test("redirects unauthenticated visitors to the sign-in page", async ({ page }) => {
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login\?next=%2Fdashboard/);
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
});

test("validates credentials before calling the backend", async ({ page }) => {
  const loginRequests: string[] = [];
  await page.route("**/api/auth/login", (route) => {
    loginRequests.push(route.request().url());
    return route.fulfill({ status: 400, contentType: "application/json", body: JSON.stringify({ error: "bad" }) });
  });
  await page.goto("/login");
  await page.waitForLoadState("networkidle");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("Enter a valid email address")).toBeVisible();
  await expect(page.getByText("Password is required")).toBeVisible();
  expect(loginRequests).toHaveLength(0);
});
