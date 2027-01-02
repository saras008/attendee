// Disposable TLS round-robin proxy, one request per connection.
// Ports alternate between the two logical API servers, then their workers.
import { readFileSync } from "node:fs";
import { connect } from "node:net";
import { createServer } from "node:tls";

const [key, cert, ...args] = process.argv.slice(2);
const ports = args.map(Number);
if (ports.length < 2 || ports.length % 2 || ports.some(p => !Number.isInteger(p) || p <= 0 || p > 65535)) {
  throw new Error("Expected equal groups of loopback ports");
}
let next = 0;
const server = createServer({
  key: readFileSync(key),
  cert: readFileSync(cert),
  minVersion: "TLSv1.2",
}, client => {
  const upstream = connect(ports[next], "127.0.0.1");
  next = (next + 1) % ports.length;
  client.setNoDelay(true);
  upstream.setNoDelay(true);
  client.on("error", () => upstream.destroy());
  upstream.on("error", () => client.destroy());
  client.on("close", () => upstream.destroy());
  client.pipe(upstream).pipe(client);
});
server.listen(0, "127.0.0.1", 2048, () => console.log(server.address().port));
