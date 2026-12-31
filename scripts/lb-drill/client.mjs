import { request } from "node:https";
import { readFileSync } from "node:fs";
import { setTimeout as wait } from "node:timers/promises";

const ca = readFileSync("/cert");
const goal = process.argv[2];
const deadline = Date.now() + 32000;
const localPaths = [
  "/api/backend/admin/database-backups/archives",
  "/api/backend/reports/governance?offset=1",
  "/api/backend/admin/system-health",
];

function hit(path, host = "dashboard.test") {
  return new Promise((resolve, reject) => {
    const req = request({
      servername: "dashboard.test", host: "dashboard.test", port: 8443, path, ca, agent: false, timeout: 5000,
      headers: {
        host, "X-Forwarded-Host": "forged", "X-Forwarded-For": "forged",
        "X-Forwarded-Proto": "http", "X-Forwarded-Port": "80",
        Forwarded: "forged", "X-Real-IP": "forged",
      },
    }, res => {
      let body = "";
      res.on("data", data => { body += data; });
      res.on("end", () => resolve(res.statusCode === 200 ? body : String(res.statusCode)));
    });
    req.on("timeout", () => req.destroy(new Error("client timeout")));
    req.on("error", error => {
      if (error.code === "ECONNREFUSED") resolve("not-listening");
      else reject(error);
    });
    req.end();
  });
}

let last;
do {
  const results = [];
  for (let i = 0; i < 6; i++) results.push(await hit("/api/backend/auth/permissions"));
  const ordinary = [...new Set(results)].sort().join(",");
  const local = await Promise.all(localPaths.map(path => hit(path)));
  last = {ordinary, local};
  if (ordinary === goal && local.every(v => v === (goal.includes("primary") ? "primary" : "503"))) {
    if (await hit("/api/health/lb") !== "404" || await hit("/login", "wrong.test") !== "403") {
      throw new Error("public access boundary failed");
    }
    console.log("Verified", goal);
    process.exit(0);
  }
  await wait(500);
} while (Date.now() < deadline);
throw new Error("Unexpected routing " + JSON.stringify(last));
