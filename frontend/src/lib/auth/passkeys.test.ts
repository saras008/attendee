import { afterEach, expect, it, vi } from "vitest";
import { answerPasskey } from "./passkeys";

afterEach(() => vi.unstubAllGlobals());

it("registers on browsers without WebAuthn JSON helpers", async () => {
  class Credential {
    id = "AQ";
    type = "public-key";
    rawId = new Uint8Array([1]).buffer;
    response = { clientDataJSON: this.rawId, attestationObject: new Uint8Array([255]).buffer };
    getClientExtensionResults() { return {}; }
  }
  const create = vi.fn(async () => new Credential());
  vi.stubGlobal("PublicKeyCredential", Credential);
  vi.stubGlobal("navigator", { credentials: { create } });
  const proof = await answerPasskey({action: "register", challenge_id: "test", options: {
    challenge: "_w", rp: { name: "Test" }, user: { id: "AQ", name: "Test", displayName: "Test" },
    pubKeyCredParams: [{type: "public-key", alg: -7}],
  }});
  expect(create).toHaveBeenCalledWith({publicKey: expect.objectContaining({challenge: new Uint8Array([255])})});
  expect(proof.credential.response).toMatchObject({attestationObject: "_w", clientDataJSON: "AQ"});
});

it("authenticates with binary options and serializes the assertion without native JSON helpers", async () => {
  class Credential {
    id = "AQ";
    type = "public-key";
    rawId = new Uint8Array([1]).buffer;
    response = { clientDataJSON: this.rawId, authenticatorData: this.rawId, signature: this.rawId, userHandle: null };
    getClientExtensionResults() { return {}; }
  }
  const get = vi.fn(async () => new Credential());
  vi.stubGlobal("PublicKeyCredential", Credential);
  vi.stubGlobal("navigator", { credentials: { get } });
  const proof = await answerPasskey({action: "authenticate", challenge_id: "test", options: {
    challenge: "_w", allowCredentials: [{type: "public-key", id: "AQ"}],
  }});
  expect(get).toHaveBeenCalledWith({publicKey: expect.objectContaining({
    allowCredentials: [{type: "public-key", id: new Uint8Array([1])}],
  })});
  expect(proof.credential.response).toMatchObject({signature: "AQ", userHandle: null});
});

it("reports a mismatched local hostname before starting verification", async () => {
  vi.stubGlobal("window", {location: {hostname: "127.0.0.1"}});
  await expect(answerPasskey({action: "authenticate", challenge_id: "test", options: {
    challenge: "_w", rpId: "localhost",
  }})).rejects.toThrow("http://localhost:3000/login");
});
