"use client";

import { useQueryClient } from "@tanstack/react-query";
import { landing, menuFor, type Workspace } from "@/lib/workspace";
import { api } from "@/lib/api/client";
import Image from "next/image";
import { zodResolver } from "@hookform/resolvers/zod";
import { LoaderCircle, LockKeyhole, Mail } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useSession } from "@/hooks/use-session";
import type { SessionPayload } from "@/lib/api/types";
import { endpoints } from "@/lib/api/endpoints";
import { answerPasskey, PasskeyError, type PasskeyPrompt } from "@/lib/auth/passkeys";

import { AuthenticatorSetup } from "./authenticator-setup";

const loginSchema = z.object({
  email: z.email("Enter a valid email address"),
  password: z.string().min(1, "Password is required"),
});

type LoginValues = z.infer<typeof loginSchema>;

export default function LoginPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { session, isLoading } = useSession();
  const [onboarding, setOnboarding] = useState(false);
  const [allowTotp, setAllowTotp] = useState(false);
  const [useTotp, setUseTotp] = useState(false);
  const [otp, setOtp] = useState("");
  const [setup, setSetup] = useState<{ email: string; secret: string } | null>(null);
  const [enterOtp, setEnterOtp] = useState(false);
  const [recovery, setRecovery] = useState(false);
  const [codes, setCodes] = useState<string[]>([]);
  const [code, setCode] = useState("");
  const [serverError, setServerError] = useState("");
  const [nextPath] = useState(() => {
    if (typeof window === "undefined") return "/dashboard";
    const next = new URLSearchParams(window.location.search).get("next");
    return next?.startsWith("/") && !next.startsWith("//") && !next.includes("\\") ? next : "/dashboard";
  });

  useEffect(() => {
    if (!session || isLoading) return;
    if (session.user.monitor_only || new URLSearchParams(window.location.search).has("next")) {
      router.replace(nextPath);
      return;
    }
    let active = true;
    const pages = menuFor(session.permissions);
    void api.get<Workspace>("workspace").then(
      data => { if (active) router.replace(landing(pages, data?.options?.home)); },
      () => { if (active) router.replace(landing(pages)); },
    );
    return () => { active = false; };
  }, [session, isLoading, nextPath, router]);

  const form = useForm<LoginValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });

  async function onSubmit(values: LoginValues) {
    setServerError("");
    try {
      const submit = (extra: object) => fetch(endpoints.auth.login, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({ ...values, ...extra }),
      });
      if (codes.length) setCodes([]);
      let extra: object = recovery ? { recovery_code: code.trim() } : {
        ...(onboarding && { onboarding_code: code.trim(), use_totp: useTotp }),
        ...(enterOtp && { otp }),
      };
      let response = await submit(extra);
      for (let turn = 0; response.status === 202 && turn < 4; turn++) {
        const prompt = await response.json() as PasskeyPrompt | {
          action: "onboarding" | "linked" | "registered" | "totp" | "recovered";
          allow_totp?: boolean; setup_key?: string; recovery_codes?: string[]; ticket?: string;
        };
        if (prompt.action === "totp") {
          setSetup(prompt.setup_key ? { email: values.email, secret: prompt.setup_key } : null);
          setEnterOtp(true);
          setOtp("");
          return;
        }
        if (prompt.action === "onboarding" || prompt.action === "recovered") {
          setAllowTotp(!!prompt.allow_totp);
          setRecovery(false);
          setCode(prompt.ticket ?? "");
          setOnboarding(true);
          return;
        }
        if (prompt.action === "linked") {
          setOnboarding(false);
          setCode("");
          extra = {};
          response = await submit(extra);
          continue;
        }
        if (prompt.action === "registered") {
          setOnboarding(false);
          setCode("");
          setSetup(null);
          setOtp("");
          setEnterOtp(false);
          setUseTotp(false);
          setCodes(prompt.recovery_codes ?? []);
          return;
        }
        if (!("options" in prompt)) throw new Error("Invalid passkey prompt");
        const proof = await answerPasskey(prompt);
        response = await submit({ ...extra, proof });
      }
      if (response.status !== 200) {
        const body = await response.json().catch(() => ({}));
        const messages: Record<string, string> = {
          web_origin_unavailable: "Alamat portal ini belum diizinkan untuk Passkey. Gunakan alamat resmi organisasi.",
          independent_onboarding_required: "Contact your administrator to set up a verified security address and passkey.",
          onboarding_code_invalid: "The setup code is invalid or expired. Request a new code.",
          otp_invalid: "Kode salah atau sudah digunakan. Coba kode berikutnya.",
          recovery_invalid: "Kode pemulihan tidak valid.",
          web_role_required: "Akun ini tidak memiliki akses web. Gunakan aplikasi mobile.",
          passkey_required: "Super Admin wajib memakai Passkey. Gunakan kode pemulihan untuk mendaftar ulang.",
          passkey_invalid: "Passkey verification failed. Try again.",
          web_challenge_expired: "Verification expired. Sign in again.",
        };
        if (recovery && response.status === 409 && String(body.error).includes("Pusat keamanan")) {
          setServerError("Pemulihan menunggu persetujuan administrator lain. Setelah disetujui, ulangi dengan kode yang sama.");
          return;
        }
        setServerError(messages[body.error] ?? "Unable to sign in with those credentials.");
        return;
      }
      const verifiedSession: SessionPayload = await response.json();
      await queryClient.cancelQueries({ queryKey: ["session"], exact: true });
      queryClient.setQueryData(["session"], verifiedSession);
    } catch (error) {
      setServerError(error instanceof PasskeyError ? error.message : "Login terhenti. Periksa koneksi dan coba lagi.");
    }
  }

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = form;

  return (
    <main className="flex min-h-screen items-center justify-center bg-[radial-gradient(circle_at_top_left,_hsl(221_83%_53%_/_0.12),_transparent_42%)] p-4">
      <div className="w-full max-w-md space-y-6">
        <div className="flex items-center justify-center gap-3">
          <Image src="/grm.png" alt="" width={44} height={44} className="shrink-0 rounded-full bg-white" />
          <div>
            <p className="text-lg font-semibold tracking-tight">GRM attendance</p>
            <p className="text-xs text-muted-foreground">Administration portal</p>
          </div>
        </div>

        <Card className="shadow-xl">
          <CardHeader className="space-y-1">
            <CardTitle className="text-xl">Sign in</CardTitle>
            <CardDescription>
              Use your organization account. Sessions are stored in secure HttpOnly cookies.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
              {serverError ? (
                <div
                  role="alert"
                  className="rounded-md border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm text-destructive"
                >
                  {serverError}
                </div>
              ) : null}

              <div className="space-y-1.5">
                <label htmlFor="email" className="text-sm font-medium">
                  Email address
                </label>
                <div className="relative">
                  <Mail className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
                  <Input
                    id="email"
                    readOnly={!!setup}
                    type="email"
                    autoComplete="username"
                    placeholder="admin@example.com"
                    className="pl-9"
                    aria-invalid={Boolean(errors.email)}
                    {...register("email")}
                  />
                </div>
                {errors.email ? (
                  <p className="text-xs text-destructive">{errors.email.message}</p>
                ) : null}
              </div>

              <div className="space-y-1.5">
                <label htmlFor="password" className="text-sm font-medium">
                  Password
                </label>
                <div className="relative">
                  <LockKeyhole className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
                  <Input
                    id="password"
                    type="password"
                    autoComplete="current-password"
                    className="pl-9"
                    aria-invalid={Boolean(errors.password)}
                    {...register("password")}
                  />
                </div>
                {errors.password ? (
                  <p className="text-xs text-destructive">{errors.password.message}</p>
                ) : null}
              </div>

              {codes.length > 0 && <section className="space-y-2 rounded-md border p-3 text-sm">
                <strong>Simpan kode pemulihan sebelum melanjutkan</strong>
                <p>Kode hanya ditampilkan sekali. Simpan di tempat aman. Pemulihan membatalkan seluruh kode lama dan sesi web.</p>
                <pre className="select-all text-xs">{codes.join("\n")}</pre>
                <p>Masuk kembali dengan Passkey atau kode Authenticator berikutnya.</p>
              </section>}
              {onboarding && !enterOtp && <div className="space-y-2">
                <label htmlFor="setup-code" className="text-sm font-medium">One-time setup code</label>
                <Input id="setup-code" type="password" autoComplete="one-time-code" maxLength={128}
                  value={code} onChange={event => setCode(event.target.value)} />
                <p className="text-xs text-muted-foreground">Gunakan kode aktivasi dari administrator yang berlaku 15 menit. Setiap domain memerlukan Passkey tersendiri.</p>
                {allowTotp && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={useTotp}
                  onChange={e => setUseTotp(e.target.checked)} />Gunakan aplikasi Authenticator sebagai pengganti Passkey</label>}
              </div>}
              {enterOtp && <div className="space-y-2 text-sm">
                {setup && <AuthenticatorSetup {...setup} />}
                <label htmlFor="otp">Kode Authenticator</label>
                <Input id="otp" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" required maxLength={6}
                  value={otp} onChange={e => setOtp(e.target.value)} />
              </div>}
              {recovery && <div className="space-y-2 text-sm">
                <label htmlFor="recovery">Kode pemulihan</label>
                <Input id="recovery" type="password" required minLength={16} value={code} onChange={e => setCode(e.target.value)} />
                <p>Melanjutkan akan mencabut sesi web dan faktor lama. Daftarkan ulang 2FA sebelum masuk.</p>
              </div>}
              <Button type="submit" className="w-full" disabled={isSubmitting}>
                {isSubmitting ? <LoaderCircle className="animate-spin" /> : null}
                {isSubmitting ? "Signing in…" : codes.length ? "Kode sudah disimpan, lanjut masuk" : recovery ? "Pulihkan akses" : enterOtp ? "Verifikasi kode" : onboarding ? useTotp ? "Atur Authenticator" : "Set up passkey" : "Sign in"}
              </Button>
              {!codes.length && <button type="button" disabled={isSubmitting} className="w-full text-sm underline"
                onClick={() => {
                  setRecovery(!recovery); setCode(""); setOtp(""); setEnterOtp(false); setServerError("");
                  setUseTotp(false); setOnboarding(false); setSetup(null);
                }}>{recovery ? "Kembali ke login" : "Gunakan kode pemulihan"}</button>}
            </form>
          </CardContent>
        </Card>

        <p className="text-center text-xs text-muted-foreground">
          Access is permission-aware. The FastAPI backend remains authoritative for all actions.
        </p>
      </div>
    </main>
  );
}
