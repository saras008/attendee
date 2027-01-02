import assert from "node:assert/strict";
import { Agent, request } from "node:https";
import { readFileSync } from "node:fs";
import { setTimeout as wait } from "node:timers/promises";

const ca = readFileSync("/cert");
const goal = process.argv[2];
const start = performance.now();
const ordinaryPath = "/api/backend/auth/permissions";
const expected = goal.split(",");
const statuses = {};
const securityHeaders = {
  "strict-transport-security": "max-age=31536000",
  "x-content-type-options": "nosniff",
  "x-frame-options": "DENY",
  "referrer-policy": "strict-origin-when-cross-origin",
};
const localPaths = [
  "/api/backend/admin/database-backups/archives",
  "/api/backend/reports/governance?offset=1",
  "/api/backend/admin/system-health",
];

function hit(path, host = "dashboard.test", options = {}, requireReuse = false) {
  return new Promise((resolve, reject) => {
    const req = request({
      servername: "dashboard.test", host: "dashboard.test", port: 8443, path, ca, agent: false, timeout: 5000, ...options,
      headers: {
        host, "X-Forwarded-Host": "forged", "X-Forwarded-For": "forged",
        "X-Forwarded-Proto": "http", "X-Forwarded-Port": "80",
        Forwarded: "forged", "X-Real-IP": "forged",
      },
    }, res => {
      if (requireReuse) assert.ok(req.reusedSocket, "Measured request opened a new socket");
      if (res.statusCode === 200) {
        assert.ok(res.socket.authorized);
        assert.ok(["TLSv1.2", "TLSv1.3"].includes(res.socket.getProtocol()));
        for (const [key, value] of Object.entries(securityHeaders)) assert.equal(res.headers[key], value);
      }
      res.on("error", reject);
      let body = "";
      res.on("data", data => { body += data; });
      res.on("end", () => resolve(res.statusCode === 200 ? body : String(res.statusCode)));
    });
    req.on("timeout", () => req.destroy(new Error("client timeout")));
    req.on("error", error => {
      if (["ECONNREFUSED", "ECONNRESET"].includes(error.code)) resolve(error.code);
      else reject(error);
    });
    req.end();
  });
}

// Open the TLS sockets before the timed requests, matching the API drill.
// Require actual reuse so a cold connection cannot silently enter the sample.
async function burst() {
  const count = 1000;
  const agent = new Agent({ keepAlive: true, maxSockets: count, maxFreeSockets: count });
  try {
    const warm = await Promise.all(Array.from({ length: count }, () =>
      hit(ordinaryPath, "dashboard.test", { agent, timeout: 15000 })));
    assert.ok(warm.every(role => expected.includes(role)), "Warm-up returned an unexpected backend");
    await wait(0);
    assert.equal(Object.values(agent.freeSockets).flat().length, count, "TLS sockets not ready");
    const begin = performance.now();
    const requests = Array.from({ length: count }, async () => {
      const role = await hit(ordinaryPath, "dashboard.test", { agent }, true);
      return { role, ms: performance.now() - begin };
    });
    const dispatch = performance.now() - begin;
    const samples = (await Promise.all(requests)).sort((a, b) => a.ms - b.ms);
    const roles = Object.fromEntries(expected.map(role => [role, samples.filter(s => s.role === role).length]));
    const errors = samples.filter(s => !expected.includes(s.role)).length;
    const p95 = samples[Math.ceil(count * 0.95) - 1].ms;
    console.log("LB_BURST", JSON.stringify({ goal, count, roles, errors,
      dispatch_ms: Math.ceil(dispatch), p95_ms: Math.ceil(p95), meets_target: errors === 0 && p95 <= 1000 }));
    assert.equal(errors, 0);
    assert.ok(Object.values(roles).every(n => n > 0));
    return p95 <= 1000;
  } finally {
    agent.destroy();
  }
}

let last;
do {
  const results = [];
  for (let i = 0; i < 6; i++) {
    const answer = await hit(ordinaryPath);
    statuses[answer] = (statuses[answer] ?? 0) + 1;
    results.push(answer);
  }
  const ordinary = [...new Set(results)].sort().join(",");
  const local = await Promise.all(localPaths.map(path => hit(path)));
  last = {ordinary, local};
  if (ordinary === goal && local.every(v => v === (goal.includes("primary") ? "primary" : "503"))) {
    console.log("LB_TRANSITION", JSON.stringify({ goal, probe_ms: Math.ceil(performance.now() - start), statuses }));
    if (await hit("/api/health/lb") !== "404" || await hit("/api/v1/auth/me") !== "404" || await hit("/login", "wrong.test") !== "403") {
      throw new Error("public access boundary failed");
    }
    await assert.rejects(hit(ordinaryPath, "dashboard.test", { servername: "wrong.test" }),
      { code: "ERR_TLS_CERT_ALTNAME_INVALID" });
    const timed = process.argv[3] === "--burst-1000";
    const fast = !timed || await burst();
    // Only a hard stop tests an unplanned transition with a healthy peer.
    // Startup and the deliberate loss of both peers will necessarily see 503s.
    const lost = process.argv[4] === "hard-stop" &&
      Object.keys(statuses).some(answer => !["primary", "secondary"].includes(answer));
    console.log("Verified routing", goal);
    process.exitCode = timed && (!fast || lost) ? 3 : 0;
    break;
  }
  await wait(500);
  if (performance.now() - start >= 32000) {
    throw new Error("Unexpected routing " + JSON.stringify(last));
  }
} while (true);
