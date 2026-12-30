import { api } from "@/lib/api/client";

export type PasskeyPrompt = {
  action: "register" | "authenticate";
  challenge_id: string;
  options: PublicKeyCredentialCreationOptionsJSON | PublicKeyCredentialRequestOptionsJSON;
};

export async function answerPasskey(prompt: PasskeyPrompt) {
  if (typeof PublicKeyCredential === "undefined" || !PublicKeyCredential.parseRequestOptionsFromJSON) {
    throw new Error("Passkey support is required");
  }
  const credential = prompt.action === "register"
    ? await navigator.credentials.create({
        publicKey: PublicKeyCredential.parseCreationOptionsFromJSON(prompt.options as PublicKeyCredentialCreationOptionsJSON),
      })
    : await navigator.credentials.get({
        publicKey: PublicKeyCredential.parseRequestOptionsFromJSON(prompt.options as PublicKeyCredentialRequestOptionsJSON),
      });
  if (!(credential instanceof PublicKeyCredential)) throw new Error("Passkey verification cancelled");
  return { challenge_id: prompt.challenge_id, credential: credential.toJSON() };
}

export async function stepUp() {
  const prompt = await api.post<PasskeyPrompt>("auth/web/step-up", {});
  if (prompt.action !== "authenticate") throw new Error("Passkey required");
  const proof = await answerPasskey(prompt);
  const result = await api.post<{ verified: boolean }>("auth/web/step-up", { proof });
  if (!result.verified) throw new Error("Verification failed");
}
