"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Fingerprint, LoaderCircle, LockKeyhole, Mail } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useSession } from "@/hooks/use-session";
import { endpoints } from "@/lib/api/endpoints";
import { answerPasskey, type PasskeyPrompt } from "@/lib/auth/passkeys";

const loginSchema = z.object({
  email: z.email("Enter a valid email address"),
  password: z.string().min(1, "Password is required"),
});

type LoginValues = z.infer<typeof loginSchema>;

export default function LoginPage() {
  const router = useRouter();
  const { session, isLoading, refresh } = useSession();
  const [onboarding, setOnboarding] = useState(false);
  const [code, setCode] = useState("");
  const [serverError, setServerError] = useState("");
  const [nextPath] = useState(() => {
    if (typeof window === "undefined") return "/dashboard";
    const next = new URLSearchParams(window.location.search).get("next");
    return next?.startsWith("/") && !next.startsWith("//") ? next : "/dashboard";
  });

  useEffect(() => {
    if (session && !isLoading) router.replace(nextPath);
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
      let extra: object = onboarding ? { onboarding_code: code } : {};
      let response = await submit(extra);
      for (let turn = 0; response.status === 202 && turn < 4; turn++) {
        const prompt = await response.json() as PasskeyPrompt | { action: "onboarding" | "registered" };
        if (prompt.action === "onboarding") {
          setOnboarding(true);
          return;
        }
        if (prompt.action === "registered") {
          setOnboarding(false);
          setCode("");
          extra = {};
          response = await submit(extra);
          continue;
        }
        if (!("options" in prompt)) throw new Error("Invalid passkey prompt");
        const proof = await answerPasskey(prompt);
        response = await submit({ ...extra, proof });
      }
      if (response.status !== 200) {
        const body = await response.json().catch(() => ({}));
        const messages: Record<string, string> = {
          independent_onboarding_required: "Contact your administrator to set up a verified security address and passkey.",
          onboarding_code_invalid: "The setup code is invalid or expired. Request a new code.",
          passkey_invalid: "Passkey verification failed. Try again.",
          web_challenge_expired: "Verification expired. Sign in again.",
        };
        setServerError(messages[body.error] ?? "Unable to sign in with those credentials.");
        return;
      }
      await refresh();
      router.replace(nextPath);
      router.refresh();
    } catch {
      setServerError("Sign-in was interrupted. Use a passkey-compatible browser and try again.");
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
          <div className="flex size-11 items-center justify-center rounded-xl bg-primary text-primary-foreground shadow-lg">
            <Fingerprint className="size-6" />
          </div>
          <div>
            <p className="text-lg font-semibold tracking-tight">Smart Attendance</p>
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

              {onboarding && <div className="space-y-2">
                <label htmlFor="setup-code" className="text-sm font-medium">One-time setup code</label>
                <Input id="setup-code" type="password" autoComplete="one-time-code" maxLength={128}
                  value={code} onChange={event => setCode(event.target.value)} />
                <p className="text-xs text-muted-foreground">Enter the code from your administrator, then create and verify your passkey.</p>
              </div>}
              <Button type="submit" className="w-full" disabled={isSubmitting}>
                {isSubmitting ? <LoaderCircle className="animate-spin" /> : null}
                {isSubmitting ? "Signing in…" : onboarding ? "Set up passkey" : "Sign in"}
              </Button>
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
