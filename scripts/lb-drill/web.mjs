// Real web health handler against a disposable HTTP API double.
import { createServer } from "node:http";
import { existsSync } from "node:fs";
import { GET } from "./route.ts";

createServer((req, res) => {
  if (req.url !== "/health/lb" || req.method !== "GET" || req.headers.cookie) {
    res.writeHead(400).end();
    return;
  }
  if (existsSync("/tmp/degraded")) {
    res.writeHead(503).end('{"status":"unavailable"}');
  } else {
    res.writeHead(200).end('{"status":"ready"}');
  }
}).listen(8000, "127.0.0.1");

createServer(async (req, res) => {
  if (req.url === "/api/health/lb") {
    const upstream = await GET();
    res.writeHead(upstream.status).end(await upstream.text());
    return;
  }
  const h = req.headers;
  if (h.host !== "dashboard.test" || h["x-forwarded-host"] !== h.host ||
      h["x-forwarded-proto"] !== "https" || h["x-forwarded-port"] !== "443" ||
      !h["x-forwarded-for"] ||
      h["x-forwarded-for"].includes("forged") || h.forwarded || h["x-real-ip"]) {
    res.writeHead(400).end("invalid headers");
    return;
  }
  res.writeHead(200).end(process.env.ROLE);
}).listen(3000, "0.0.0.0");
