// @vitest-environment node
import { NextRequest } from "next/server";
import { expect, it } from "vitest";
import { proxy } from "./proxy";

it.each(["/grm.png", "/icon.png?v=1"])("serves %s before login", (path) => {
  expect(proxy(new NextRequest("https://example.test" + path)).status).toBe(200);
});

it("still requires a session for the dashboard", () => {
  const response = proxy(new NextRequest("https://example.test/dashboard"));
  expect(response.headers.get("location")).toBe("https://example.test/login?next=%2Fdashboard");
});
