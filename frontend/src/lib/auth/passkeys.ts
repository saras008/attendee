import { api } from "@/lib/api/client";

export type PasskeyPrompt = {
  action: "register" | "authenticate";
  challenge_id: string;
  options: PublicKeyCredentialCreationOptionsJSON | PublicKeyCredentialRequestOptionsJSON;
};

// Older WebAuthn implementations accept binary options but lack the JSON helpers.
function decode(value: string) {
  const raw = atob(value.replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from(raw, c => c.charCodeAt(0));
}

function encode(value: ArrayBuffer) {
  let raw = "";
  for (const byte of new Uint8Array(value)) raw += String.fromCharCode(byte);
  return btoa(raw).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function descriptor(item: PublicKeyCredentialDescriptorJSON) {
  return { ...item, id: decode(item.id) };
}

function serialize(key: PublicKeyCredential) {
  if (typeof key.toJSON === "function") return key.toJSON();
  const response = key.response as AuthenticatorAttestationResponse | AuthenticatorAssertionResponse;
  return {
    id: key.id, type: key.type, rawId: encode(key.rawId),
    clientExtensionResults: key.getClientExtensionResults(),
    response: {
      clientDataJSON: encode(response.clientDataJSON),
      ...("attestationObject" in response
        ? { attestationObject: encode(response.attestationObject) }
        : { authenticatorData: encode(response.authenticatorData), signature: encode(response.signature),
            userHandle: response.userHandle ? encode(response.userHandle) : null }),
    },
  };
}

export class PasskeyError extends Error {}

export async function answerPasskey(prompt: PasskeyPrompt) {
  const options = prompt.options;
  const rp = "rp" in options ? options.rp.id : options.rpId;
  if (rp === "localhost" && window.location.hostname !== "localhost") {
    throw new PasskeyError("Buka http://localhost:3000/login untuk menggunakan Passkey lokal.");
  }
  if (typeof PublicKeyCredential === "undefined" || !navigator.credentials) {
    throw new PasskeyError("Buka portal langsung di Safari atau Chrome terbaru melalui HTTPS atau localhost.");
  }
  let credential: Credential | null;
  try {
    if (prompt.action === "register" && "rp" in options) {
      const publicKey = typeof PublicKeyCredential.parseCreationOptionsFromJSON === "function"
        ? PublicKeyCredential.parseCreationOptionsFromJSON(options)
        : { ...options, challenge: decode(options.challenge), user: { ...options.user, id: decode(options.user.id) },
            excludeCredentials: options.excludeCredentials?.map(descriptor) } as PublicKeyCredentialCreationOptions;
      credential = await navigator.credentials.create({ publicKey });
    } else if (prompt.action === "authenticate" && !("rp" in options)) {
      const publicKey = typeof PublicKeyCredential.parseRequestOptionsFromJSON === "function"
        ? PublicKeyCredential.parseRequestOptionsFromJSON(options)
        : { ...options, challenge: decode(options.challenge),
            allowCredentials: options.allowCredentials?.map(descriptor) } as PublicKeyCredentialRequestOptions;
      credential = await navigator.credentials.get({ publicKey });
    } else {
      throw new PasskeyError("Permintaan Passkey tidak valid. Muat ulang halaman.");
    }
  } catch (error) {
    if (error instanceof PasskeyError) throw error;
    const name = error instanceof Error ? error.name : "";
    if (name === "SecurityError") throw new PasskeyError("Alamat portal tidak cocok dengan domain Passkey. Buka alamat resmi di tab baru.");
    if (name === "NotAllowedError" || name === "AbortError") {
      throw new PasskeyError("Verifikasi dibatalkan, waktunya habis, atau browser menolak akses. Coba lagi dan selesaikan pilihan Passkey di perangkat.");
    }
    throw new PasskeyError("Browser gagal memproses Passkey. Coba Safari atau Chrome terbaru.");
  }
  if (!(credential instanceof PublicKeyCredential)) throw new PasskeyError("Verifikasi Passkey dibatalkan.");
  return { challenge_id: prompt.challenge_id, credential: serialize(credential) };
}

export async function stepUp(exportRequest = false) {
  const path = "auth/web/step-up";
  const purpose = { web_origin: window.location.origin, export_request: exportRequest };
  const prompt = await api.post<PasskeyPrompt | { action: "totp" }>(path, purpose);
  const answer = prompt.action === "totp"
    ? { otp: window.prompt("Masukkan kode Authenticator baru (6 digit)")?.trim() }
    : { proof: await answerPasskey(prompt) };
  if ("otp" in answer && !answer.otp) throw new Error("Verifikasi dibatalkan");
  const result = await api.post<{ verified: boolean }>(path, { ...purpose, ...answer });
  if (!result.verified) throw new Error("Verification failed");
}
